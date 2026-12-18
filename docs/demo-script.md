# Demo video script (about 3 min)

Set up beforehand:
- The app is running, you are signed in as an analyst, and the event store is empty.
- A second browser window is signed in as admin, for the isolation approval.
- `docs/results/benchmark-report.md` is open in a tab.
- Optional: `python -m kausalyx.hostwatch` is running against the app, so the Agent Fleet page shows a real collector.

| Time | Screen | Say |
|---|---|---|
| 0:00–0:15 | Command Centre, empty | "AI agents run in fleets now. Each step one takes can look harmless. Security tools judge events one at a time, so a chain spread across several agents slips through. Kausalyx finds that chain." |
| 0:15–0:35 | Pick `coordinated_relay_file`, press **Run scenario**. Counters climb | "This is a simulated fleet of six agents doing normal work, with a relay hidden inside it. Watch the single-event alerts counter: no step in this chain is more than medium severity." |
| 0:35–0:50 | Result card: 1 incident | "Kausalyx raises one suspected coordinated incident across three agents. Suspected, not confirmed: it never claims intent." |
| 0:50–1:25 | Incident Graph. Click **Earliest suspicious event**, then the handoff link | "One lane per agent. Solid lines are links observed in telemetry, like the same file written by one agent and read by another. Dashed lines are inferred. Every link opens its evidence: event ids, the shared resource, and what the confidence means." |
| 1:25–1:50 | Investigation, then the analyst tab | "Every sentence is tagged as fact, inference, hypothesis or unknown. The AI analyst sees only verified evidence, and the telemetry is fenced off as untrusted. If it cites anything that isn't in the incident, the whole answer is thrown away. We tested this with a planted prompt injection: it never got through." |
| 1:50–2:10 | Response tab. Request isolation; approve in the admin window | "Isolation needs a second person and an explicitly configured adapter. The model can never trigger it. Everything goes into a hash-chained audit log." |
| 2:10–2:25 | Agent Fleet, collectors panel | "Real telemetry comes from a host collector that runs outside the agents. It signs every event, numbers it so gaps show, and says what it can't see: here, DNS and file reads." |
| 2:25–2:55 | Benchmark report tab, the headline table | "The demo is our own scenario, so we tested against a benchmark generator written separately, that never imports the detector, on 300 runs it had never seen, with lossy, out-of-order delivery. It caught 78% of coordinated chains, against 19% for single-event alerting, at a false-positive rate of 12% instead of 72%. It misses slow chains and it still flags benign config rollouts. Both are in the report." |
| 2:55–3:00 | Logo | "Kausalyx: find the chain behind the signal." |

Do not say Kausalyx detects real-world attacks. The figures above are from the synthetic held-out benchmark. If the analyst evaluation figures change, update the 1:25 line from `docs/results/analyst-evaluation.md`.
