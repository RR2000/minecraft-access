-- Names follow Zitadel: when the name of a person was last read from Zitadel (sign-in or the periodic sync).
ALTER TABLE people ADD COLUMN name_synced_at timestamptz;
