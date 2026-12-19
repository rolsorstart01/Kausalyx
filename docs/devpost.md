# Kausalyx: find the chain behind the signal

## Inspiration

Companies now run fleets of AI agents that read files, call tools, write code and talk to the network. Security tooling still judges one event at a time. A multi-agent incident can be built from steps that each look routine: one agent reads a config, another stages a file, a third changes a permission, a fourth sends a request out. No single alert fires. We wanted the tool an investigator reaches for afterwards, one that asks *how are these events connected?* instead of *is this event bad?*

## What it does

Kausalyx collects agent telemetry independently of what the agents claim, correlates it **across agents**, and reconstructs incidents as an evidence-backed graph:

- **Incident graph.** One lane per agent with events on a shared timeline. Cross-agent links are drawn solid when observed in telemetry and dashed when inferred. Click any link to see the evidence events behind it, jump to the earliest suspicious event, filter by agent, or replay the incident over time.
- **Reconstruction.** Nine questions answered for each incident. Every sentence is tagged as an observed fact, an inferred relationship, a hypothesis or an unknown.
- **Escalation ladder.** Isolated anomaly → related activity → suspected coordinated incident → confirmed policy violation → confirmed security incident. The software never goes past "suspected"; a human confirms.
- **Response with guardrails.** Assign, escalate, notify (in-app, email, webhook), and isolation that needs a second approver and an explicitly configured adapter. Every action is hash-chained in an audit log.
- **Reports** for executives (short, plain) and engineers (every event, link and uncertainty).

In the demo, three agents carry out a relay in which no event is more than medium severity. A conventional single-event rule fires **zero** alerts. Kausalyx links nine events into one suspected coordinated incident and shows exactly why.

## How we built it

- **Backend.** Python, FastAPI and pydantic. The telemetry schema includes HMAC integrity and sequence-gap detection. A real collector uses PEP 578 audit hooks inside agent processes. A streaming correlation engine applies ten explainable relationship rules, union-find clustering and a transparent score. Storage is SQLite with migrations and a hash-chained audit log.
- **Intelligence in three layers.** Deterministic policy rules; a small per-role sequence anomaly model with train, calibration, validation and test splits; and an optional local LM analyst whose output is schema-validated, may only cite existing evidence, and is always labelled untrusted. The app works fully offline without it.
- **Frontend.** React, Vite and strict TypeScript with hand-written CSS (no Tailwind), Lucide icons and a custom SVG graph. Live updates come over WebSockets.

## Results, with honest caveats

On 600 held-out synthetic runs across 12 scenario types, Kausalyx flagged coordinated incidents with precision 1.00, recall 1.00 and a false-positive rate of 0.00. The single-event baseline managed 0.33, 0.20 and 0.29. **The same person wrote the simulator and the detector**, so this shows the design works as intended. It does not show that real attacks are caught. We publish the weak spots too: one scenario at 86% ladder accuracy, and a reconstruction that misses the tampered agent under telemetry manipulation. A real-process lab run (benign plus relay) behaved as expected: no incident for benign, one suspected incident for the relay.

## Challenges

Keeping the system honest was the hard part. It never claims intent, never claims an email was delivered when only the relay accepted it, never lets the model invent evidence, and labels every inference as one.

## What's next

An out-of-process collector (eBPF or a container runtime), Postgres, evaluation on telemetry we did not write ourselves, and red-team scenarios designed by someone else.

## Built with

python, fastapi, pydantic, sqlite, react, typescript, vite, websockets, lucide, playwright, docker
