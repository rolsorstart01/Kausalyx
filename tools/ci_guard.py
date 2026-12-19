"""CI guard: frozen benchmark artifacts stay unchanged, the ledger stays append-only,
and no obvious secret is committed. Run from the repository root:

    python tools/ci_guard.py <base-ref>

<base-ref> is the commit the change is compared with (the PR base, or HEAD~1 on a push).
Exit status 1 lists every problem found. Uses only git and the standard library."""
from __future__ import annotations

import re
import subprocess
import sys

FROZEN = ("benchmark/frozen/", "docs/results/benchmark-report.md", "benchmark/results/")
LEDGERS = ("benchmark/results/kxeval-ledger.jsonl",)
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"), "private key block"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key id"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"), "GitHub token"),
    (re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{32,}\b"), "API secret key"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "Slack token"),
]
SKIP_SECRET_SCAN = ("benchmark/data/", "benchmark/results/", "frontend/package-lock.json")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def main(base: str) -> int:
    problems: list[str] = []
    # A sanitized judge snapshot begins with one commit and has no HEAD~1.
    # Compare its first commit with Git's empty tree; never silently substitute
    # for an explicitly supplied, missing base ref.
    root_snapshot = base == "HEAD~1" and subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD~1"], capture_output=True
    ).returncode != 0
    comparison = ("4b825dc642cb6eb9a060e54bf8d69288fbee4904", "HEAD") if root_snapshot else (f"{base}...HEAD",)
    for line in git("diff", "--name-status", *comparison, "--", *FROZEN).splitlines():
        status, *paths = line.split("\t")
        path = paths[-1]
        if status.startswith("A"):
            continue  # new result files are fine; existing ones are frozen
        if status.startswith("M") and path in LEDGERS:
            old = git("show", f"{base}:{path}")
            new = open(path, encoding="utf-8").read()
            if not new.startswith(old):
                problems.append(f"{path}: ledger rows were changed or removed (append-only)")
            continue
        problems.append(f"{path}: frozen artifact {status} (only additions are allowed)")
    for path in git("ls-files").splitlines():
        if path.startswith(SKIP_SECRET_SCAN):
            continue
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except (IsADirectoryError, FileNotFoundError):
            continue
        for pat, what in SECRET_PATTERNS:
            if pat.search(text):
                problems.append(f"{path}: looks like a committed {what}")
    for p in problems:
        print("ci_guard:", p)
    print(f"ci_guard: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "HEAD~1"))
