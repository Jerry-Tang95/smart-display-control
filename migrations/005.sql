BEGIN;
CREATE TABLE lottery_settings(
  id INTEGER PRIMARY KEY CHECK(id=1),
  enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
  revision INTEGER NOT NULL DEFAULT 1,
  screen_revision INTEGER NOT NULL DEFAULT 1,
  frozen INTEGER NOT NULL DEFAULT 0 CHECK(frozen IN (0,1))
);
INSERT INTO lottery_settings(id) VALUES(1);
CREATE TABLE lottery_staff(user_id INTEGER PRIMARY KEY REFERENCES users ON DELETE CASCADE);
CREATE TABLE lottery_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL CHECK(status IN ('draft','live','paused','ended')),
  config TEXT NOT NULL CHECK(json_valid(config)),
  created REAL NOT NULL,
  published REAL,
  ended REAL
);
-- A single screen has at most one published pool, including a paused one.
CREATE UNIQUE INDEX lottery_current ON lottery_events((1)) WHERE status IN ('live','paused');
CREATE TABLE lottery_entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event INTEGER NOT NULL REFERENCES lottery_events,
  created REAL NOT NULL,
  pin_hash TEXT,
  token TEXT UNIQUE,
  issued_by TEXT,
  expires REAL,
  request TEXT UNIQUE,
  style TEXT,
  outcome INTEGER,
  drawn REAL,
  claimed REAL,
  claimed_by TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  blocked_until REAL NOT NULL DEFAULT 0,
  CHECK((drawn IS NULL AND outcome IS NULL AND request IS NULL AND claimed IS NULL) OR
        (drawn IS NOT NULL AND outcome IS NOT NULL AND outcome>=-1 AND request IS NOT NULL AND style IS NOT NULL)),
  CHECK(claimed IS NULL OR (claimed_by IS NOT NULL AND outcome>=0))
);
CREATE INDEX lottery_outcomes ON lottery_entries(event,outcome,drawn);
CREATE INDEX lottery_receipts ON lottery_entries(event,drawn DESC);
CREATE INDEX lottery_pending ON lottery_entries(event,expires) WHERE drawn IS NULL;
CREATE TABLE lottery_audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event INTEGER REFERENCES lottery_events,
  entry INTEGER REFERENCES lottery_entries,
  at REAL NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL
);
CREATE INDEX lottery_history ON lottery_audit(event,id DESC);
PRAGMA user_version=5;
COMMIT;
