"""Operator commands (v1).

  python -m kausalyx.admin backup  --out PATH      consistent online copy, verified (integrity + audit chain)
  python -m kausalyx.admin verify  PATH            check a database or backup file
  python -m kausalyx.admin restore PATH            replace the configured database with a verified backup
                                                   (stop the server first; the old file is kept)
  python -m kausalyx.admin retention --days N      delete non-incident telemetry older than N days
  python -m kausalyx.admin openapi --out PATH      export the OpenAPI document generated from the code
  python -m kausalyx.admin clear-demo --yes        empty a store that holds only simulated demo data, so it can
                                                   take live telemetry (refused if it holds any live event)

The database is the one KX_DB_PATH names. backup, retention and restore write an audit entry.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _settings():  # noqa: ANN202
    from .config import Settings
    return Settings()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m kausalyx.admin", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup"); b.add_argument("--out", required=True)
    v = sub.add_parser("verify"); v.add_argument("path")
    r = sub.add_parser("restore"); r.add_argument("path"); r.add_argument("--yes", action="store_true",
                                                                         help="confirm the server is stopped")
    t = sub.add_parser("retention"); t.add_argument("--days", type=float, required=True)
    o = sub.add_parser("openapi"); o.add_argument("--out", required=True)
    c = sub.add_parser("clear-demo"); c.add_argument("--yes", action="store_true", help="confirm the server is stopped")
    a = ap.parse_args(argv)

    from . import db as dbm
    if a.cmd == "verify":
        out = dbm.check_file(a.path)
    elif a.cmd == "restore":
        if not a.yes:
            ap.error("restore replaces the database: stop the server, then pass --yes")
        st = _settings()
        out = dbm.restore_file(a.path, st.db_path)
        d = dbm.Database(st.db_path)  # applies any newer migrations to an older backup
        d.audit("admin-cli", "restore", None, {"from": str(a.path), "previous_copy": out["previous_copy"]})
    elif a.cmd == "openapi":
        os.environ.setdefault("KX_MODE", "dev")  # the schema does not depend on secrets; no server is started
        from .api import create_app
        from .config import Settings
        spec = create_app(Settings()).openapi()
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n")
        out = {"written": a.out, "paths": len(spec.get("paths", {}))}
    elif a.cmd == "clear-demo":
        if not a.yes:
            ap.error("clear-demo deletes the demo events and incidents: stop the server, then pass --yes")
        from .service import Service
        svc = Service(_settings())
        if svc.store_holds(simulated=False):
            out = {"ok": False, "error": "the store holds live telemetry; clear-demo only empties demo-only stores"}
        else:
            n = (svc.db.one("SELECT COUNT(*) n FROM events") or {}).get("n", 0)
            svc.reset("admin-cli")
            out = {"ok": True, "deleted_events": n}
    else:
        from .service import Service
        svc = Service(_settings())
        out = svc.backup(Path(a.out), "admin-cli") if a.cmd == "backup" else svc.apply_retention(a.days, "admin-cli")
    print(json.dumps(out, indent=2, default=str))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
