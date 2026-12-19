# Kausalyx judge site: spec sheet and video plan

Built against release candidate `99c1d07` (`1.0.0rc1`). PR #2 and PR #3 were merged into main on 2026-12-19. v1.0 is not tagged yet.

---

## Part 1. Spec sheet: what the site is

| Item | Value |
|---|---|
| File | `judge-site/index.html`: one self-contained page with no external fonts, scripts or images |
| Data file | `judge-site/demo-run.json`: raw API output from the two recorded demo runs |
| Network | None. The page makes no requests, so it works offline. |
| Secrets | None. No tokens, passwords, keys, emails or real hostnames (checked by search). |
| Offensive content | None. There is no attack tooling and no exploit code. Demo addresses are documentation ranges (`203.0.113.0/24`) and placeholders (`example-drop.net`). |
| Screens | Desktop and phone width (tested at 1280 px and 390 px, with no sideways scrolling) |
| Source of truth | Every figure is copied from a repo document named on the page: `docs/v1/BENCHMARK_RESULTS.md`, `WINDOWS_VALIDATION.md`, `ARCHITECTURE.md` and `KNOWN_LIMITATIONS.md`. |

### Sections

1. **Header and status banner.** Name, tagline and release status: a candidate, merged into main but not tagged. It warns that all detection figures are synthetic.
2. **Project overview.** The problem (harmless-looking steps spread across agents), what Kausalyx does, and four fact cards: 10 correlation rules, human-approved response, 158 + 28 tests, and the hostwatch collector.
3. **Release timeline.** 13 rows from the git history, from PR #1's merge to the candidate. It covers the kxeval-3 split retirement, the kxeval-4 freeze-before-change rule, the single test run, both Windows runs, the merge of PR #2 and PR #3, and the open step (a tag after your approval).
4. **Architecture.** A diagram of collectors, API, service, SQLite, WebSocket hub, investigation and UI. It also lists the design choices and the security posture.
5. **Verified synthetic benchmarks.** Held-out test results: recall 0.787 (240/305) and FPR 0.054 (53/973). The single-event baseline scored 0.344 / 0.689. A table covers dev, val and test, with notes on the strict match, the run level and the shipped detector hash. A table of weak spots covers ci_artifact_relay, dns_shared_infra_relay, dns_tunnel_relay and key_step_missing.
6. **Windows caveat.** One workstation, run without elevation as an admin account under UAC. No separate standard account was tested. Run 1 failed and was fixed. Run 2 passed 18/18 with measured figures.
7. **Benign demo walkthrough (SIMULATED).** Six steps, then two recorded runs:
   - A three-agent relay through a shared file became incident KX-0001: critical, score 0.9997, 0 single-event alerts, 426 s event time to detection. The section shows the chain diagram, timeline, links with evidence class, completeness (partial), unobserved stages, uncertainties, next steps, and the ten-section explanation (collapsed).
   - A benign coincidence raised 0 incidents.
8. **Known limitations.** Six bullets.

### How the site was made (if a judge asks)

- The demo data came from a real run of the candidate's built-in simulator on a throwaway development database. The API answers were saved to `demo-run.json` and rendered into the page. Nothing in the page was typed in by hand.
- The benchmark figures are the frozen results files. Nothing was re-run or tuned for the site.

---

## Part 2. What you have to do in the video

**Target length: 3 to 4 minutes.** Record your screen with your voice over it. Windows: Win+Alt+R (Xbox Game Bar), or OBS.

### Before you record (about 10 minutes)

1. Close anything private: email, chat and other browser tabs. Hide your desktop icons and taskbar notifications (Focus assist on).
2. Open `index.html` in your browser. Zoom to 110 to 125 % so text is readable on video.
3. To show the live app as well (optional, recommended), start it with a **separate demo database** in PowerShell, from the repo's `backend` folder, with its venv active:

   ```powershell
   $env:KX_MODE = "dev"
   $env:KX_DB_PATH = "demo\kausalyx-video.db"
   $env:KX_ADMIN_PASSWORD = "<pick a throwaway password>"
   python -m uvicorn --factory kausalyx.api:create_app --port 8000
   ```

   The frontend must be built once first (`cd frontend; npm ci; npm run build`). Then open http://127.0.0.1:8000.
4. **Never show on screen:** the PowerShell window while you type the password, `initial-credentials.txt`, any `.env` file, or a browser address bar holding a token. Sign in once before recording, so the login form is not in the video.
5. Do a dry run once. The UI picks a random seed for each run, so the incident ID, score and timings may differ from the site. That is expected. Do not claim the numbers match exactly.

### Shot list and what to say

| # | Time | On screen | What to say (adjust to your own words) |
|---|---|---|---|
| 1 | 0:00–0:20 | Site header | "This is Kausalyx: it finds the chain behind the signal. When several AI agents each do something that looks harmless, Kausalyx connects those steps into one incident. This is a release candidate, and every detection number you'll see is from synthetic data." |
| 2 | 0:20–0:45 | Project overview | Explain the problem in one sentence. Point to "Human-approved": "It recommends containment, but it never cuts off an agent by itself. Isolation needs two people." |
| 3 | 0:45–1:15 | Architecture diagram | Follow the arrows: collectors, then the signed ingest API, then the correlation service, then storage and the UI. Mention that demo and live data never mix, and that the collector runs without admin rights. |
| 4 | 1:15–2:00 | Benchmarks | "On a held-out test split, frozen before we changed the detector and run once, it caught 240 of 305 coordinated chains, with a 5.4 % false-positive rate. Flagging any single high-severity event catches only a third, and flags most benign activity." **Then scroll to the weak spots and say them:** "It struggles with CI pipelines that look like attacks, and with DNS-only chains. We report that rather than hide it." |
| 5 | 2:00–2:25 | Windows caveat | "We tested the Windows collector on one real PC, without elevation. The first run found real bugs, which we fixed. The second run passed 18 of 18. It hasn't been tested on a separate standard-user account yet." |
| 6 | 2:25–3:20 | Live app (or the site's demo section) | Command Centre: pick `coordinated_relay_file`, press **Run scenario**, and point out the SIMULATED label. Open the incident in Investigation: show the timeline, one observed link, completeness "partial", and "not observed". Open the graph briefly. Then run `benign_coincidence` with "Clear the event store first" ticked and show that no incident is raised. |
| 7 | 3:20–3:40 | Known limitations, then the header | "Synthetic data only, single node, and Windows was tested on one machine. Next we'll add expected-pipeline awareness and a new dataset." End on the tagline. |

### Do not say or show

- Do not say it "detects real attacks" or give real-world accuracy. Every figure is synthetic.
- Do not call the test split "untouched" or "unseen" now. It was run once and is consumed.
- Do not say v1.0 is tagged or released. The code is merged into main, but the version is still `1.0.0rc1` and untagged.
- Do not say it works on macOS, or that it was tested on a standard Windows account.
- Do not press Approve on an isolation request on camera as if it acted on a real system. If you show isolation at all, say that no isolation adapter is configured by default, so an approval is only recorded, and that it needs a second approver.
- Do not show passwords, tokens, the credentials file, or your email address.

### After recording

1. Watch it once to check for any password, token, email or private tab on screen.
2. Keep the video local until you decide to submit. Nothing has been published or submitted.
3. Optional: delete the demo database (`backend\demo\kausalyx-video.db`) afterwards.
