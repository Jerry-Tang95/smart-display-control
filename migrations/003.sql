BEGIN;
-- A lost HTTP response must not create an extra file on a retry. No file
-- content or session secret is kept here. Receipts are not restored.
CREATE TABLE upload_receipts (
  owner INTEGER NOT NULL,
  request_id TEXT NOT NULL,
  resource TEXT NOT NULL CHECK(resource IN ('media','music')),
  item INTEGER NOT NULL,
  signature TEXT NOT NULL,
  created REAL NOT NULL,
  PRIMARY KEY (owner, request_id)
);
CREATE INDEX upload_receipts_created ON upload_receipts(created);
PRAGMA user_version=3;
COMMIT;
