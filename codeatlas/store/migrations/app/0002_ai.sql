-- AI consent details and citation-validation stats (SPEC §11.2, §11.5), additive to contracts-v1.
--
-- The consent dialog names a provider and model; consent is recorded for exactly that pair,
-- so switching the active provider asks again. validation_json holds the citation-validator
-- counts of one answer (ValidationStats) for the SPEC §18.5 evaluation.
ALTER TABLE repos ADD COLUMN ai_consent_provider TEXT;
ALTER TABLE repos ADD COLUMN ai_consent_model TEXT;
ALTER TABLE repos ADD COLUMN ai_consent_at TEXT;
ALTER TABLE ai_usage ADD COLUMN validation_json TEXT;
