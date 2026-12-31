BEGIN;
-- Published events can leave the working list while their receipts stay redeemable.
ALTER TABLE lottery_events ADD COLUMN deleted_at REAL;
-- Original redemption terms survive later edits, including a renamed prize.
ALTER TABLE lottery_entries ADD COLUMN award TEXT CHECK(award IS NULL OR json_valid(award));
CREATE INDEX lottery_expiry ON lottery_entries(event, json_extract(award, '$.claim_by'))
    WHERE outcome>=0 AND claimed IS NULL;
PRAGMA user_version=6;
COMMIT;
