-- AI consent per repository and provider (SPEC §11.2), additive to contracts-v1.
--
-- repos.ai_consent* recorded one provider at a time, so consenting to a second provider
-- silently replaced the first. Each grant is now its own row. repos.ai_consent stays 1 while
-- any grant exists, and the other repos.ai_consent_* columns describe the latest grant.
CREATE TABLE repo_consents (
    repo_id         TEXT NOT NULL REFERENCES repos (id) ON DELETE CASCADE,
    provider        TEXT NOT NULL,
    model           TEXT,                       -- model shown in the consent dialog
    granted_at      TEXT NOT NULL,
    PRIMARY KEY (repo_id, provider)
);

INSERT INTO repo_consents (repo_id, provider, model, granted_at)
SELECT id, ai_consent_provider, ai_consent_model, COALESCE(ai_consent_at, updated_at)
FROM repos
WHERE ai_consent = 1 AND ai_consent_provider IS NOT NULL;
