ALTER TABLE calls ADD COLUMN turn_epoch bigint NOT NULL DEFAULT 0;
ALTER TABLE calls ADD COLUMN turn_claim_id text;
ALTER TABLE calls ADD COLUMN turn_claim_hash text;
ALTER TABLE turns ADD COLUMN turn_epoch bigint NOT NULL DEFAULT 0;
