-- Phase 9d: the account's photo for the CV's round slot, and when it last changed.
ALTER TABLE profiles ADD COLUMN photo BLOB;
ALTER TABLE profiles ADD COLUMN photo_at TEXT;
