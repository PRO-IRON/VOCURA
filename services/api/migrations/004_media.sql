ALTER TABLE escalations
  ADD COLUMN owner_session text,
  ADD COLUMN owner_role text,
  ADD COLUMN attempt text,
  ADD COLUMN caller_received boolean NOT NULL DEFAULT false,
  ADD COLUMN staff_received boolean NOT NULL DEFAULT false,
  ADD COLUMN deadline timestamptz;
CREATE INDEX escalations_deadline ON escalations(deadline) WHERE deadline IS NOT NULL;
