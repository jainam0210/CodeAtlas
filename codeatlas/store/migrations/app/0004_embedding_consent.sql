-- Bulk embedding and query transmission require a grant separate from AI generation.
ALTER TABLE repos ADD COLUMN embedding_consent_model TEXT;
