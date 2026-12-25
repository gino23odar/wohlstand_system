# Wohlstand • scale and cost decisions

**Decision as of 24 December 2026.** Run one local FastAPI process, a SQLite database, a durable work queue, an event journal and one background worker. Keep AI calls on demand. Leave RabbitMQ and Kafka off. Reassess them independently using the measurements below. Either could remain unnecessary for the life of a personal project.

## Operating budget

| Component | Initial choice | Added recurring provider charge |
|---|---|---:|
| Interface and backend | Local browser and Python process | $0 |
| Data, documents and search | Local SQLite, full-text index and disk | $0 |
| Background work | SQLite queue plus event table | $0 |
| Routine decisions and scheduling | Local rules, including time overrides and evidence counts | $0 |
| AI assistance, optional | Installed local Ollama model or copy and paste | $0 for local inference software |
| ChatGPT plan, optional | Existing eligible Plus allowance, only when explicitly requested | $0 incremental while using included allowance |

This budget assumes existing hardware, storage, internet and subscription. It excludes electricity, future storage purchases, extra ChatGPT credits and any paid data sources. No hosted services, new subscriptions, model downloads or API keys are required to use the core planner. Its first dependency installation needs internet. Every monitored public page adds network traffic and may have usage restrictions. Use only sources you can access.

For electricity, use **incremental wattage × hours per day × 30 ÷ 1,000 × your marginal price per kWh**. Measure at the wall and compare with what the computer would otherwise draw. For example, an extra 200 W for 30 minutes daily uses 3 kWh per 30 days. Keeping a machine awake 24 hours daily for an extra 50 W uses 36 kWh. Both are hypothetical. Prefer running checks while the PC is already on. Overdue checks run on restart.

## When to change the architecture

These are proposed operating targets for a personal planner. They are neither vendor limits nor automatic migration rules. A larger document library and a faster live event stream have different costs.

| Signal | What to investigate first | Decision |
|---|---|---|
| One PC, even with 10,000 sources per question | Inspect actual edit times, queue wait, journal growth and disk space | Continue local SQLite while targets hold. |
| Source edits exceed 250 ms at p95 across at least 100 typical edits | Look for repeated document reads, unnecessary copies, large origin groups and stale indexes | Improve affected-branch queries, then maintain per-origin aggregates if needed. No broker fixes expensive evidence evaluation. |
| More than 1,000 new documents per day, or a backlog lasting more than 15 minutes | Measure input rate, fetch time, model time, free memory and effective processing rate separately | Batch and deduplicate refreshes, tune the worker and consider splitting network and indexing workers. This is a measurement checkpoint. |
| Two or more independent worker machines **or** persistent dispatch contention | Check for spare CPU/GPU and lock waits first. Require p95 claim latency above 50 ms **and** p95 ready-to-start wait above 5 s, with idle capacity, in three consecutive 15-minute windows with at least 100 jobs each. | Pilot RabbitMQ if remote workers genuinely need independent job delivery or if dispatch is the proven bottleneck. |
| Frequent write contention or writers on different machines | Measure concurrent writes, lock errors and write duration | Keep SQLite behind one owner or move shared application state to PostgreSQL. Never put a live WAL database on a network share. |
| Three independent consumers needing replay, or sustained journal input beyond tested capacity | Time a full rebuild of all required consumer state. At 10 events/s there are 864,000 events/day. At 100 events/s there are 8.64 million/day. | Pilot Kafka if three consumers require independent replay and the rebuild takes over 30 min, or if sustained ingest causes growing lag after batching and indexing. Verify the bottleneck is journal delivery. |
| 100+ events/s for an hour with a replay requirement | Load-test at twice observed peak, including a failed consumer and a catch-up run | Validate Kafka against a batched PostgreSQL journal. Keep the simpler option if it meets the service targets. |

A consumer is an independent application that reads the same change history for its own purpose. Search indexing, forecast evaluation and historical backtesting could qualify. Three interchangeable workers taking jobs from a queue form one logical consumer group for that work.

### Worked example

With 1,000 documents daily and four hours of uptime, the system has 14.4 seconds per document on average. One worker taking 30 seconds per document completes only 480 documents in that window. The remaining 520 accumulate. A broker would store the backlog but would leave that processing rate unchanged. First reduce model work, skip duplicates, or increase effective processing capacity. At two seconds per document, a single worker needs about 33 minutes for the same batch.

For a future event journal, one million events per day at 1 KiB per event is approximately 28.6 GiB over 30 days before indexes, copies or replication. Plan retention, disk capacity and backup costs before adding infrastructure. Document text belongs in the versioned document store. Events carry references.

## What the local tests show

These results are from disposable storage in a development environment. They are a comparison of two versions of the same workload. Run the included script on the target machine before sizing anything.

| Synthetic workload | Measured result |
|---|---:|
| One question with 1,000 added context records, optimized p95 edit | 1.557 ms |
| One question with 10,000 added context records, previous p95 edit | 262.304 ms |
| Same larger workload, optimized p95 edit | 8.309 ms |
| 10,000 previously queued jobs with empty bodies, one worker | 0.3354 s to claim and acknowledge |
| One million small reference events appended in batches of 250 | 1.8464 s |
| Read those one million events by cursor with no downstream computations | 0.37524 s |

The edit probe toggles one of three synthetic payment records 24 times, including a branch recalculation and accepted revision. It measures the synchronous application operation, excluding background indexing. The first implementation copied all source links on each claim revision. The current version scans compact metadata for that branch and reconstructs historical links from immutable source versions at the recorded revision. The historical and current evidence paths are tested separately.

These tests exclude web latency, model inference, multiple writers, remote delivery, cold disk recovery and actual search-index or forecast rebuilds. The read-only journal result cannot establish full consumer replay time. Neither broker was installed or benchmarked.

From the extracted project folder after setup, run the following with the virtual environment's Python.

```bash
python benchmark.py
python benchmark.py --sources 10000 --events 1000000 --jobs 10000
```

The three JSON files alongside this guide record both current tests and the earlier larger run. The benchmark creates temporary data only.

## Measurement and migration procedure

**Activity** shows p95 wait and claim time for up to the most recent 1,000 successful jobs in 15 minutes, queue state, oldest ready job, recent failures, completions and the daily event count. Wait is measured from the most recent ready time until the worker starts the attempt. Claim time covers the local transaction up to the job update. The dashboard does not infer idle capacity or retain three separate measurement windows. Sample the page or the operations endpoint every 15 minutes during a representative backlog. Confirm worker, disk and model utilization separately.

1. **Start locally.** The planner saves changes, event rows and new jobs in the same transaction. The worker claims work with a two-minute lease, retries up to three attempts, checks the source revision and commits the result alongside completion. The event endpoint accepts a monotonically increasing cursor. This first release retains all accepted history and job rows. Monitor the database size.
2. **Before a broker.** Record a week of arrival rate, operating hours, peak batch sizes and failures. Test interrupted work and monitor disk growth. Add per-origin aggregates if evidence edits become expensive. Isolate slow network jobs from full-text indexing if the single worker is saturated.
3. **RabbitMQ pilot.** Use pending job records as a transactional outbox. A relay publishes the job ID, input revision, operation, priority and idempotency key. Mark publication after a publisher confirmation. Use bounded prefetch, durable queues and manual acknowledgement after the result commits. On duplicate delivery, return the existing result. Keep stale-result rejection, retry ceilings and dead-letter review. Start with one worker class. Switch it back to database delivery if the trial misses its latency or maintenance target.
4. **Kafka pilot.** Publish domain events keyed by goal or source with an immutable event ID, schema version and revision pointer. Assign each independent projection a group and commit offsets after its durable output. Retain source snapshots at least as long as replay needs them. Test restart, skipped duplicates, event ordering per key, rebuilding from a checkpoint and a consumer outage. Run a shadow consumer before cutover. Retain the existing journal until the projected counts and output match.
5. **Keep operating costs visible.** Self-hosting still consumes disk, memory, power and administration time. A single machine does not provide high availability. Keep backups outside the machine. Continue with the local queue if a broker adds no measured benefit.

## ChatGPT and local inference

The app uses the documented local-project **Sign in with ChatGPT** flow. An eligible account can grant plan usage separately from identity. Local sign-in does not import prior ChatGPT conversations. The app requests the account's model catalog and uses a streaming response with storage disabled. It rejects incomplete results. A denied permission, unavailable provider or usage limit stops the request. There is no API-key billing fallback.

Before making a request, check [ChatGPT usage settings](https://chatgpt.com/settings/usage) for plan sharing, credit permissions and app limits. If you need certainty that no OpenAI credits are consumed, keep the connection off and use the local planner or local inference. For an existing research report, import the relevant document or paste its text. Verify its cited sources separately.

### Official references

- [OpenAI local and open-source plan usage](https://developers.openai.com/siwc/token-sharing-open-source) and [integration cookbook](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt)
- [OpenAI account sessions and usage](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions) and [inference requirements](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)
- [ChatGPT and API billing](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)
- [SQLite write-ahead logging](https://sqlite.org/wal.html)
- [RabbitMQ queues](https://www.rabbitmq.com/docs/queues) and [delivery reliability](https://www.rabbitmq.com/docs/reliability)
- [Apache Kafka introduction](https://kafka.apache.org/intro/)
- [Ollama local chat API](https://docs.ollama.com/api/chat)
