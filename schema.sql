PRAGMA foreign_keys = ON;

-- An accepted run is an atomic group of new revisions. No other row changes.
CREATE TABLE IF NOT EXISTS run (
  id INTEGER PRIMARY KEY,
  accepted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reason TEXT NOT NULL,
  mode TEXT NOT NULL CHECK(mode IN ('incremental','full')),
  evaluated_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revision (
  item TEXT NOT NULL,
  run_id INTEGER NOT NULL REFERENCES run(id),
  kind TEXT NOT NULL,
  value_json TEXT NOT NULL CHECK(json_valid(value_json)),
  PRIMARY KEY(item, run_id)
);

-- Points to the exact inputs used, including which fields the rule read.
CREATE TABLE IF NOT EXISTS lineage (
  child TEXT NOT NULL, child_run INTEGER NOT NULL,
  parent TEXT NOT NULL, parent_run INTEGER NOT NULL,
  fields_json TEXT NOT NULL CHECK(json_valid(fields_json)),
  PRIMARY KEY(child, child_run, parent),
  FOREIGN KEY(child, child_run) REFERENCES revision(item, run_id),
  FOREIGN KEY(parent, parent_run) REFERENCES revision(item, run_id)
);
CREATE INDEX IF NOT EXISTS downstream ON lineage(parent, parent_run);

CREATE VIEW IF NOT EXISTS current_item AS
SELECT r.* FROM revision AS r
JOIN (SELECT item, max(run_id) AS last_run FROM revision GROUP BY item) AS latest
ON r.item=latest.item AND r.run_id=latest.last_run;

CREATE TABLE IF NOT EXISTS head(
 item TEXT PRIMARY KEY,run_id INTEGER NOT NULL,scope TEXT NOT NULL,kind TEXT NOT NULL,
 FOREIGN KEY(item,run_id) REFERENCES revision(item,run_id)
);
CREATE INDEX IF NOT EXISTS by_scope ON head(scope,kind);
CREATE TABLE IF NOT EXISTS document(digest TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(item UNINDEXED, title, body, prefix='2 3');
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS progress(id TEXT PRIMARY KEY, completed INTEGER NOT NULL, title TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS custom_task(
 id TEXT PRIMARY KEY, scope TEXT NOT NULL, title TEXT NOT NULL, minutes INTEGER NOT NULL,
 priority INTEGER NOT NULL, after_id TEXT);
CREATE TABLE IF NOT EXISTS job(
 id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, action TEXT NOT NULL,
 item TEXT NOT NULL, revision INTEGER NOT NULL, priority INTEGER NOT NULL,
 state TEXT NOT NULL DEFAULT 'ready', created REAL NOT NULL, available REAL NOT NULL,
 attempt INTEGER NOT NULL DEFAULT 0, lease TEXT, deadline REAL, started REAL, completed REAL,
 err TEXT, claim_ms REAL, wait_ms REAL);
CREATE INDEX IF NOT EXISTS ready_jobs ON job(state,priority DESC,available,id);
CREATE INDEX IF NOT EXISTS job_history ON job(completed);
CREATE INDEX IF NOT EXISTS job_leases ON job(state,deadline);
CREATE TABLE IF NOT EXISTS event(
 id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, name TEXT NOT NULL,
 item TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS event_time ON event(at);
CREATE TABLE IF NOT EXISTS monitor(
 item TEXT PRIMARY KEY,rev INTEGER NOT NULL,due REAL NOT NULL, last_check REAL,
 proposal TEXT REFERENCES document(digest), message TEXT);
CREATE INDEX IF NOT EXISTS checks_due ON monitor(due);

-- Stable rowid for FTS updates even when the revision changes.
CREATE TABLE IF NOT EXISTS catalog(
 id INTEGER PRIMARY KEY, item TEXT UNIQUE NOT NULL, scope TEXT NOT NULL,
 run_id INTEGER NOT NULL,active INTEGER NOT NULL, title TEXT NOT NULL,
 origin TEXT NOT NULL, stance TEXT NOT NULL, risk TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS catalog_scope ON catalog(scope,active,id);
CREATE INDEX IF NOT EXISTS catalog_active ON catalog(active,id);

-- One local balance sheet per date and one cash-flow entry per month.
-- Source amounts and rates are decimal strings. Only record references enter events.
CREATE TABLE IF NOT EXISTS finance_record(
  kind TEXT NOT NULL CHECK(kind IN ('balance', 'flow')),
  period TEXT NOT NULL,
  payload TEXT NOT NULL CHECK(json_valid(payload)),
  PRIMARY KEY(kind, period)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS strategy(
  kind TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL,
  body TEXT NOT NULL CHECK(json_valid(body)), modified REAL NOT NULL,
  PRIMARY KEY(kind,id)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS watch_slot(
  item TEXT PRIMARY KEY, kind TEXT NOT NULL, revision INTEGER NOT NULL,
  due REAL NOT NULL, checked REAL, message TEXT
);
CREATE TABLE IF NOT EXISTS lead(
  id INTEGER PRIMARY KEY, watch TEXT NOT NULL, fingerprint TEXT NOT NULL,
  title TEXT NOT NULL, locator TEXT NOT NULL, excerpt TEXT NOT NULL, origin TEXT NOT NULL,
  seen REAL NOT NULL, dismissed INTEGER NOT NULL DEFAULT 0, UNIQUE(watch,fingerprint)
);
CREATE INDEX IF NOT EXISTS lead_state ON lead(dismissed,id);

CREATE TABLE IF NOT EXISTS embedding(
 item TEXT NOT NULL, rev INTEGER NOT NULL, model TEXT NOT NULL, vector TEXT NOT NULL,
 PRIMARY KEY(item,model), FOREIGN KEY(item,rev) REFERENCES revision(item,run_id)
);

CREATE TABLE IF NOT EXISTS task_pin(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, day TEXT NOT NULL,
 start INTEGER NOT NULL CHECK(start BETWEEN 0 AND 1439), token TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_log(
 id INTEGER PRIMARY KEY, task TEXT NOT NULL, title TEXT NOT NULL,
 completed INTEGER NOT NULL, original INTEGER NOT NULL, planned INTEGER NOT NULL,
 actual INTEGER, outcome TEXT, notes TEXT NOT NULL DEFAULT '',
 version INTEGER NOT NULL DEFAULT 0, reopened INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS work_recent ON work_log(reopened,completed DESC);
CREATE INDEX IF NOT EXISTS work_by_task ON work_log(task,reopened);

CREATE TABLE IF NOT EXISTS reading(
 id INTEGER PRIMARY KEY, item TEXT NOT NULL, at REAL NOT NULL, value TEXT NOT NULL,
 origin TEXT NOT NULL, active INTEGER NOT NULL, crossed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS reading_history ON reading(item,id DESC);

CREATE TABLE IF NOT EXISTS review_state(
  branch TEXT PRIMARY KEY, version INTEGER NOT NULL, action TEXT NOT NULL,
  due TEXT NOT NULL, snapshot TEXT NOT NULL CHECK(json_valid(snapshot))
);
CREATE INDEX IF NOT EXISTS catalog_version ON catalog(scope,run_id DESC);
