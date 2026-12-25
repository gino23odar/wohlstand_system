# Architecture and acceptance checks

Wohlstand is a single-user application. One FastAPI process serves the browser and owns a local SQLite database. One worker handles durable jobs while the app runs. Launchers keep the original data path so existing Research Planner workspaces reopen without an import.

## How a decision changes

1. A goal defines a question, evidence threshold, horizons and tasks. Each source records a passage, locator, origin, stance and an explained assessment of bias. The counts use distinct normalized origins. Conflicts require review.
2. The browser submits a proposed edit and its last observed research revision. The engine walks the dependency graph and compares the fields that each rule consumes. A preview writes nothing. Applying a stale preview fails. A full rebuild can revisit every branch.
3. An accepted change commits the run, revisions, input lineage, current heads, source catalog and pending jobs together. Following a revision shows the inputs used at that point. The current view can also follow newer inputs whose relevant fields did not change.
4. The worker leases work for indexing and optional monitored URLs. A changed page awaits human review. Search may lag a successful edit. A lease can be reclaimed after failure and a stale job cannot replace a newer result.
5. The weekly view is a projection of tasks, completions and available time in Lima. Work must fit in one window and follow prerequisites. Unplaced tasks stay visible. Changing availability leaves research and completion history intact.

## Boundaries

- Run on loopback. Use a trusted local account and keep the data folder outside the clone. A different process with local access may read the files. The SQLite database is not encrypted by this program.
- The core uses no external service. A monitored source, provider request or account sign-in crosses the local boundary only when enabled. Treat retrieved text and generated drafts as untrusted. Review passages before accepting.
- Keep provider credentials in the separate session file. Never attach a live database, financial export or provider session to a bug report. Use the fictional demo.
- Keep rule evaluation independent of HTTP. SQLite search, pagination, durable jobs and the event journal cover current needs. See [scale and cost decisions](Scale-and-cost.md) before changing transport or introducing brokers.

## Foundation acceptance

Run from the project root after installing `requirements.txt`.

```bash
python -m unittest discover -v
for script in static/*.js; do node --check "$script"; done
bash -n start.sh
```

The tests use temporary databases and simulated network providers. Node is only a syntax checker for development. CI runs the Python tests on Linux and Windows. For a manual check, run the demo, exclude Account C and compare the preview with the history after applying. Restore it, complete a task and change today's minutes to zero. Reopen the app and confirm that the task stays completed. Start a fresh personal workspace separately and check that no sample goals appear there.

## Browser verification

The Checks workflow runs for pull requests and pushes to main. Linux and Windows exercise the server. Linux also checks the JavaScript and launcher syntax. A separate job launches the app on an ephemeral loopback port with a temporary data folder and uses Chrome to exercise the interface, including a narrow layout. To repeat it, install `playwright==1.55.0` in the development environment and run `python ci/browser.py` with Chrome installed. Set `CHROME_BIN` to select a Chromium executable explicitly. Browser automation is only a test dependency.

## Strategy and review boundaries

Strategy pages share the loopback API and the same SQLite file. The read-only GraphQL map follows revision lineage. The decision engine and simulator use explicit opportunity assumptions. The retrieval endpoint can call a loopback model only on a requested hybrid search. Discovery and indicator jobs use the existing worker and leases. A watch's revision is checked again in the transaction that publishes results. Input changes prompt a goal-specific review. Approving a review and applying a plan change are distinct transactions.

The browser CI scenario starts with fictional evidence, sets a weekly budget, enters a manual balance, compares an option, navigates the historical graph and creates a local watch. It then searches, simulates, reschedules, pins work, records a result, triggers an indicator and acknowledges a review. It verifies the narrow layout of every Strategy tab. The suite makes no live account, feed or model requests.

The [scale criteria](Scale-and-cost.md) still govern broker or hosting decisions. Keep local deployment as the default. Inspect **Activity** for queue samples, ready work, job failures and event volume before starting a migration.
