ALTER TABLE saved_answers ADD COLUMN server_verified INTEGER NOT NULL DEFAULT 0
    CHECK (server_verified IN (0, 1));
