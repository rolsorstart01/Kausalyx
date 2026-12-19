# Judge snapshot provenance

This isolated judge snapshot is derived from Kausalyx release candidate `99c1d07a64c916d5b522600a0053c07888e3f87d`. It is not a tagged release, and it is not byte-for-byte identical to that candidate. The original candidate branch and PRs are unchanged.

## Distribution changes

- Includes application source, automated tests, synthetic benchmark tooling, recorded benchmark results, release documentation and `docs/judge-handoff/`.
- Omits the local real-process relay lab and its frozen copy, two machine-specific PID registries, and the local lab result containing a machine path. The lab response adapter therefore has no included lab workloads to control.
- Replaces historical runnable scenario-reproduction instructions in selected documentation with a benign demo guide; synthetic event generators and tests remain as source, and do not carry out attacks on real systems.
- Excludes dependencies installed on a workstation, runtime databases, credentials, logs and generated frontend builds. The `.env.example` contains configuration guidance, not live secrets.
- Uses a new single-snapshot Git history so the removed local artifacts are not reintroduced through this branch's history. Other pre-existing branches and tags in the same private repository remain separate and are not sanitized by this snapshot.
- Adapts the CI artifact guard for a root snapshot commit and enables the existing workflow on the judge branch. Remote CI has not yet run for this snapshot.

On 19 December, this snapshot separately passed 158 backend tests (one Linux-only skip), 28 benchmark-tool tests, frontend lint/build (three lint warnings), and the local secure-mode benign demo. The historical detection benchmark measurements in the handoff refer to the original candidate. The held-out kxeval-4 test is consumed; historical synthetic measurements do not establish real-world effectiveness. Windows collector validation used a non-elevated UAC-filtered administrator account, not a separate standard-user account.

Start with [the judge handoff](docs/judge-handoff/README.md) and the [benign demo](docs/judge-handoff/DEMO_AND_EVALUATION.md).
