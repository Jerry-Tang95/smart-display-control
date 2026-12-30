BEGIN;
CREATE TABLE letters (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK(kind IN ('医院寄语','员工祝福','顾客留言')),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  author TEXT NOT NULL,
  status TEXT NOT NULL,
  created REAL NOT NULL,
  request_id TEXT UNIQUE,
  consent INTEGER,
  CHECK (
    (kind <> '顾客留言' AND request_id IS NULL AND consent IS NULL
      AND status IN ('草稿','已发布','已撤下'))
    OR (kind = '顾客留言' AND request_id IS NOT NULL AND consent IS NOT NULL AND (
      (consent = 0 AND status = '仅院内查看')
      OR (consent = 1 AND status IN ('待审核','已发布','已撤下','未通过'))
    ))
  )
);
CREATE INDEX letters_public ON letters(status, id);
CREATE INDEX letters_received ON letters(created) WHERE kind = '顾客留言';
PRAGMA user_version=4;
COMMIT;
