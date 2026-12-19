"""hostwatch against real OS activity: a child "agent" process spawns a process, writes a file, opens a socket."""
import socket
import subprocess
import sys
import threading
import time

import pytest

from kausalyx.hostwatch import CAPABILITIES, HostWatch
from kausalyx.normalize import Normaliser

AGENT = """
import socket, subprocess, sys, time
time.sleep(1.5)
subprocess.run([sys.executable, "-c", "import time; time.sleep(2.5)"])
open(sys.argv[1] + "/report.txt", "w").write("x")
held = open(sys.argv[1] + "/report.txt"); time.sleep(1.0); held.close()
s = socket.create_connection(("127.0.0.1", int(sys.argv[2]))); time.sleep(2.5); s.close()
"""


@pytest.fixture
def sink():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    threading.Thread(target=srv.accept, daemon=True).start()  # one connection is all the agent makes
    yield srv.getsockname()[1]
    srv.close()


def test_hostwatch_observes_real_agent_activity(tmp_path, sink):
    watched = tmp_path / "kxagent"
    watched.mkdir()
    cfg = tmp_path / "sandbox.yaml"
    cfg.write_text("network: deny\n")
    events = []
    hw = HostWatch(["kxagent=kxagent-marker"], [str(watched)], [str(cfg)], events.append, key=b"k" * 16,
                   interval=0.2, heartbeat_s=60)
    stop = threading.Event()
    t = threading.Thread(target=hw.run, args=(stop,), daemon=True)
    t.start()
    agent = subprocess.Popen([sys.executable, "-c", AGENT, str(watched), str(sink), "kxagent-marker"])
    agent.wait(timeout=30)
    cfg.write_text("network: allow\n")
    time.sleep(1.0)
    stop.set()
    t.join(5)

    kinds = {(e["agent_id"], e["event_type"]) for e in events}
    assert ("kxagent", "process_start") in kinds          # the grandchild, attributed through ancestry
    assert ("kxagent", "file_create") in kinds
    assert ("kxagent", "net_connect") in kinds
    # the read handle is seen while held; mode is only known on Linux
    assert ("kxagent", "file_read") in kinds or ("kxagent", "file_open") in kinds
    assert any(e["event_type"] == "sandbox_config_change" for e in events)
    beat = next(e for e in events if e["event_type"] == "collector_heartbeat")
    assert beat["metadata"]["capabilities"]["dns_query"].startswith("not observed")
    # the spawned process's ancestry reaches the agent we started (Windows venv launchers add one hop)
    starts = [e for e in events if e["event_type"] == "process_start"]
    assert any(any(a.startswith(f"{agent.pid}:") for a in e["metadata"]["ancestry"]) for e in starts)
    # every event is valid, signed and sequenced for the server
    norm = Normaliser({"hostwatch": b"k" * 16}, allow_replay=True)
    results = [norm.normalise(e) for e in events]
    assert all(r.status == "accepted" and r.event.integrity.value == "verified" for r in results), \
        [r.reason for r in results if r.status != "accepted"]
    assert [e["metadata"]["seq"] for e in events] == list(range(1, len(events) + 1))
    assert set(CAPABILITIES) >= {"process_start", "net_connect", "dns_query", "file_read"}


def test_http_emitter_counts_events_it_had_to_drop():
    from kausalyx.hostwatch import http_emitter
    emit = http_emitter("http://127.0.0.1:9", "t", batch=10**9)   # nothing listens on port 9
    for i in range(5003):
        emit({"event_type": "x", "i": i})
    emit.flush()
    assert emit.dropped == 3


def _simulate_quiet_host(monkeypatch, max_age_s):
    """A quiet host: one event every 7 s, a poll tick every 1 s, a heartbeat every 15 s, for 10 minutes.
    Returns the longest time an event sat in the collector before it was POSTed."""
    import json as _json
    import urllib.request

    from kausalyx import hostwatch

    now = [0.0]
    sent_at: list[float] = []
    waits: list[float] = []
    queued: dict[str, float] = {}

    class _Resp:
        def read(self):
            return b"{}"

    def fake_urlopen(req, timeout=10):
        for e in _json.loads(req.data)["events"]:
            waits.append(now[0] - queued[e["event_id"]])
        sent_at.append(now[0])
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    emit = hostwatch.http_emitter("http://kx", "t", max_age_s=max_age_s, clock=lambda: now[0])
    n = 0
    for step in range(600):
        now[0] = float(step)
        if step % 7 == 0:
            n += 1
            queued[f"e{n}"] = now[0]
            emit({"event_id": f"e{n}", "event_type": "file_write"})
        if step % 15 == 0:
            queued[f"hb{step}"] = now[0]
            emit({"event_id": f"hb{step}", "event_type": "collector_heartbeat"})
        emit.tick()
    return max(waits), len(sent_at)


def test_quiet_host_events_leave_within_max_age(monkeypatch):
    """v0.2: before, a quiet host's events waited for the next heartbeat (up to 15 s); now at most max_age_s."""
    old_wait, old_posts = _simulate_quiet_host(monkeypatch, float("inf"))
    new_wait, new_posts = _simulate_quiet_host(monkeypatch, 2.0)
    assert old_wait >= 14.0
    assert new_wait <= 2.0
    assert new_posts <= 600 / 2 + 40  # bounded POST rate: at most one per max_age_s plus heartbeats


def test_hostwatch_does_not_report_itself_or_its_launcher():
    """The collector's command line (and its shell / su parent's) carries the --agent pattern. v1 found that
    hostwatch then reported itself, and its own docker child, as the agent. Its own tree must be excluded."""
    import os
    import psutil
    pattern = " ".join(psutil.Process().cmdline())[-12:]  # a pattern this very process matches
    hw = HostWatch([f"self={pattern}"], [], [], lambda e: None, key=None, interval=0.2, heartbeat_s=60)
    assert os.getpid() not in hw.owner
    assert not any(pid in hw.owner for pid in hw.own)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc fallback is Linux only")
def test_proc_fd_fallback_reports_read_mode(tmp_path):
    import os
    from kausalyx.hostwatch import _proc_fds
    f = tmp_path / "held.txt"
    f.write_text("x")
    with open(f) as fh, open(tmp_path / "out.txt", "w") as out:
        fds = dict(_proc_fds(os.getpid()) or [])
        assert fds.get(str(f)) == "r"
        assert fds.get(str(tmp_path / "out.txt")) == "w"


def test_refused_inspections_are_counted_not_silent(tmp_path, monkeypatch):
    """v1 Windows run: inspections refused for permissions were skipped silently. They are counted in the
    heartbeat (counters.denied), and a process start whose command line is hidden is still reported."""
    import psutil
    from kausalyx import hostwatch as hwmod

    events = []
    hw = HostWatch(["kxdeny=kxdeny-marker"], [], [], events.append, key=None, interval=0.2, heartbeat_s=60)
    agent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)", "kxdeny-marker"])
    try:
        def refuse(self, *a, **k):
            raise psutil.AccessDenied(self.pid)
        real_cmdline = psutil.Process.cmdline

        def cmdline(self):
            if self.pid == agent.pid:
                raise psutil.AccessDenied(self.pid)
            return real_cmdline(self)
        monkeypatch.setattr(psutil.Process, "net_connections", refuse)
        monkeypatch.setattr(psutil.Process, "open_files", refuse)
        monkeypatch.setattr(hwmod, "_proc_fds", lambda pid: None)
        # the command line is hidden, so match by name is impossible here; seed the owner as the matcher would
        hw.owner[agent.pid] = "kxdeny"
        monkeypatch.setattr(psutil.Process, "cmdline", cmdline)
        hw.poll()
        hw.heartbeat()
    finally:
        agent.kill()
    beat = [e for e in events if e["event_type"] == "collector_heartbeat"][-1]
    assert beat["metadata"]["counters"]["denied"] >= 2  # net_connections and open_files for the agent


@pytest.mark.skipif(sys.platform != "win32", reason="Ctrl-Break exists on Windows only")
def test_ctrl_break_stops_hostwatch_cleanly(tmp_path):
    """v1 Windows run: Ctrl-Break killed hostwatch (0xC000013A) before its final flush. It now exits 0."""
    import signal
    p = subprocess.Popen([sys.executable, "-m", "kausalyx.hostwatch", "--agent", "nothing=kx-no-such-process",
                          "--interval", "0.2"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(3)
    p.send_signal(signal.CTRL_BREAK_EVENT)
    assert p.wait(timeout=20) == 0
