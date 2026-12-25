# Wohlstand

A personal, single-user application that links source passages to a decision, a roadmap and a seven-day agenda. Track your finances and adjust the week around your life priorities. No paid provider is required. Start with the fictional example in a separate data directory.

## Working with a goal

1. Start the demo. Open **Strategy → Map** and select a source to see what feeds the weekly plan.
2. Use **Discover** to review keyword matches and **Search** to look up exact source revisions. Internet feeds and embeddings are optional.
3. Enter alternatives under **Decisions**. Check the opportunity cost and run **Simulate** to see how the assumed success rate changes the comparison with waiting.
4. In **Week**, pin a task or change the day’s availability and focus limit. After completion, use **Results** to compare planned and actual minutes.
5. Link a measured indicator in **Signals**. Open **Review** to see affected goals and preview one goal at a time. Use **Roadmap → Rebuild all** for a full preview.

See the [strategy guide](docs/Strategy.md) for formulas, data boundaries and review triggers. The [CI workflow](.github/workflows/checks.yml) checks the Linux and Windows server and exercises the demo in Chrome.

## Windows 11

1. Clone the repository or extract the whole ZIP to a writable folder. Install 64-bit Python 3.11 or newer if needed. Python 3.12 is the tested line.
2. Double-click **Demo.cmd** for the isolated example on port 8766. For your own empty workspace, double-click **Start.cmd** on port 8765. Both use a local virtual environment in the project folder. The first run installs packages from PyPI. Later runs reuse them while requirements remain unchanged.
3. Keep the console open while using the app. If the browser does not open automatically, use [your local planner](http://127.0.0.1:8765/) or [the local demo](http://127.0.0.1:8766/). Press Ctrl+C in the console to stop the server.

PowerShell from the project folder works too.

```powershell
.\Demo.cmd
```

To launch your own workspace after closing the demo, use the following.

```powershell
.\Start.cmd
```

## Linux

Use Python 3.11 or newer with venv and pip. On Ubuntu, install the matching python3-venv package if needed.

```bash
bash start.sh --demo --port 8766
```

After checking the demo, stop it and run `bash start.sh` for the personal workspace.

### Manual startup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --open
```

On Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\python.exe`. For a custom data folder or alternate port, append `--data PATH --port 8877`. Use one instance per data directory. Open the exact 127.0.0.1 address printed by the launcher. Keep it local.

## Try the example

1. Open **Why this plan?** and follow the proposed weekly work to the three fictional payment records.
2. In **Evidence**, exclude Account C. Inspect the preview before applying it. The next steps shift to validation. The long-term goal keeps its revision. Use **Excluded** to restore C.
3. Review a source, change its origin or stance and examine the result. Giving two records the same origin prevents double-counting. A challenge moves the decision into review. A contextual record contributes no vote.
4. Open **Week** and change just one day. Use 45 minutes and a start time later today, or use tomorrow if today's window has passed. See the remaining tasks move. The research version stays unchanged.
5. Compare **Rebuild goal** and **Rebuild all**. They recalculate the deterministic rules using accepted records. **Draft with AI** creates an alternative for review. Only **Apply changes** updates the current plan.
6. Open **Activity** to inspect the job queue, event count, revisions and completed work.

The in-app Load sample project button populates whichever empty workspace is open. Use Demo.cmd to keep sample records outside your main workspace. The demo directory persists across restarts.

## Use real research

- Create a goal, write one decision question and set how many distinct supporting origins you need. Edit the draft short-, medium- and long-term outcomes and the steps you would take if the threshold were met. The example horizons follow the 2027–2036 research brief.
- Add a source. Use a direct public HTTPS text page, a text file, searchable PDF, or a note. Provide the original publisher or buyer and a precise locator. Use the same origin for syndicated reports drawn from the same underlying data. The app normalizes capitalization and spacing. It cannot identify hidden common ownership.
- Select an exact passage and use **Use selected text as excerpt**. Rate incentives, selection and framing independently from 0 to 2. Unknown is a valid answer. Explain the judgment. Ratings are review cues. They never determine factual truth or automatically veto evidence.
- Mark the relationship as support, challenge or context. If a monitored page changes, the new text waits for review. Recheck the passage, stance and bias ratings before accepting. The old revision stays readable.
- The watch option checks the saved URL roughly every 24 hours while the process runs. On startup it catches up on due checks. It uses HTTPS port 443, no cookies, no redirects and no JS rendering. Use a final public link that permits access. Files and notes have no network watcher. The text importer accepts up to 4 MB, 600,000 characters and 100 PDF pages. Use trusted PDF files. Scans need separate OCR.
- Exclusion removes a source from planning and the active search index after processing. It retains history and can be reversed. A single source entry belongs to one question. Cite the same origin on each question that needs it.
- The weekly template supports one daily window plus one-day exceptions. The rolling week uses America/Lima and omits past minutes. Today's remaining time advances while Week is open. Completed tasks are recorded independently. Generated task identity uses the branch, research question, phase and title. Changing those values intentionally creates a new step. Completion history remains in Activity. Manual tasks survive branch rebuilds. An unmet or retired prerequisite leaves a dependent task in the backlog.

## Choose your priorities

Open **Profile** to edit the ten life areas and link roadmap goals. Set a measurable target and a minimum or maximum you want to protect. You can cap how many minutes the next seven days may contain or explicitly authorize an intensive period. Review the resulting order in **Week**. See [how adaptive planning works](docs/Adaptive-planning.md) for the formula and a walkthrough.

## Track your finances

Open **Finance** to record a balance sheet or a month of income and expenses. Enter PEN, USD or both and supply your own rate when using dollars. The dashboard shows net worth, changes, liquid funds, cash flow, savings rate and runway. You can link net worth to a profile target. [Finance walkthrough and formulas](docs/Finance.md)

## Optional AI

**No provider** is the default. All accepted information and deterministic calculations are local. Neither background worker jobs nor full rebuilds send prompts to language models.

**Your ChatGPT plan** can be connected through Models → Continue with ChatGPT. Sign in in the official browser flow and approve plan usage if the account is eligible. You can add or switch accounts. Check [Manage usage](https://chatgpt.com/settings/usage) to control plan sharing and credits. The app never requests a password or an OpenAI API key. You must initiate a specific AI action, review its prompt and choose a model. The first request can consume your shared allowance or eligible credits. No automatic paid fallback is configured. If access is unavailable, use the local model or manual draft flow. The ChatGPT connection provides model access without reading your ChatGPT history.

**Ollama** is optional. Run an installed local model using the default 127.0.0.1 port 11434. Models → Find local models checks the local catalog. Cloud-tagged entries are hidden. Ensure your Ollama server is configured for local-only use if privacy or cost requires it.

**Draft with AI** uses the current goal, aggregate counts and up to eight excerpts, prioritizing contrary evidence. Read the exact payload before sending it. The copy-and-paste path works with an ordinary ChatGPT conversation. **Assess passage with AI** can propose an exact quote, stance and bias rationale. Select up to 8,500 characters from longer documents. A quote absent from the selected text is rejected. Check meaning and accuracy yourself before accepting. No model is allowed to operate the application or publish changes.

## Files, privacy and recovery

The default folder is `~/.research-planner` or `%USERPROFILE%\.research-planner`. Demo data is in its `demo` subfolder. The SQLite database retains extracted text, accepted revisions, schedules, completions, job rows, events, profile, financial records, strategy settings, monitoring history and results. It does not keep the original PDF binary. Keep original files and use local disk encryption where appropriate. Nothing is automatically deleted. Monitor free space.

Stop the app before copying `planner.sqlite3` and any matching `-wal` and `-shm` files for a backup. Keep them together. Restore to a separate folder and use `--data` to verify the backup. Do not share or commit this folder. The separate account file `chatgpt-session.bin` uses Windows user protection on Windows and owner-only file permissions on Linux. On Linux, the credential file is not encrypted by the app. Exclude it from portable backups and sign in again after a move. Use Models → Sign out to revoke a session. If revocation cannot be confirmed, check ChatGPT settings.

## Engineering notes

| Area | Code |
|---|---|
| Local API, provider routing, source review and launch options | app.py |
| Decision rules, proposals, projections, version traces and calendar | planning.py, engine.py, schedule.py |
| SQLite schema, indexing, leases, retries, job metrics and event cursor | schema.sql, jobs.py |
| Personal objectives, protected limits and priority scores | life.py, static/life.js, test_life.py |
| Balance sheets, cash flow and wealth target | finance.py, static/finance.js, test_finance.py |
| Local file extraction and monitored reads | documents.py |
| Opportunity comparisons and scenarios | decisions.py, simulation.py, strategy.py |
| Graph, local search and discovery | knowledge.py, retrieval.py, discovery.py |
| Shared monitoring worker and indicators | jobs.py, watches.py, signals.py |
| Measured effort and reassessment | feedback.py, reviews.py |
| ChatGPT local authorization and streaming responses | accounts.py |
| No-build browser interface | static/ |
| Original self-contained CLI demonstration | example.py |
| Tests and measurements | test_*.py, ci/browser.py, benchmark.py, docs/ |

Local JSON routes require the `X-Planner: local` header and same origin. Keep the server bound to loopback. The evidence graph uses a local, bounded read-only GraphQL endpoint. Writes use ordinary HTTP routes. Hosting, RabbitMQ and Kafka are deferred until the documented operating conditions apply. The architecture keeps the original planning rules independent of the transport. The UI uses native JavaScript and self-contained CSS. See [Architecture](docs/Architecture.md) for data flow and acceptance checks, and [Scale and cost decisions](docs/Scale-and-cost.md) for measured results, migration criteria and official product links.

After setup, run `.venv\Scripts\python.exe -m unittest -v` or `.venv/bin/python -m unittest -v`. The tests use temporary databases, synthetic records and simulated provider responses. No real account is needed. The live sign-in, plan permissions, local model and Windows-specific launcher must be verified on the destination machine. The desktop and narrow interface were exercised through an embedded browser on Linux. The benchmark does not forecast real AI throughput.
