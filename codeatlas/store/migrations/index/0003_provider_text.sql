-- NULL denotes a legacy chunk, which must be refreshed before use with a provider.
-- An empty value means the indexed text already passed whole-file redaction.
ALTER TABLE chunks ADD COLUMN provider_text TEXT;

UPDATE files
SET is_secret_like = 1
WHERE LOWER(path) GLOB '.env*' OR LOWER(path) GLOB '*/.env*';
UPDATE files
SET is_secret_like = 0
WHERE path = '.env.example' OR path GLOB '*/.env.example';
DELETE FROM meta WHERE key = 'embedding_coverage';
