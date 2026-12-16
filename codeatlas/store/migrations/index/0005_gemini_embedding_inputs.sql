-- Gemini Embedding 2 now uses asymmetric retrieval prompts for both sides.
DELETE FROM embeddings
WHERE model GLOB 'gemini-embedding-2*' OR model GLOB 'models/gemini-embedding-2*';
DELETE FROM meta WHERE key = 'embedding_coverage';
