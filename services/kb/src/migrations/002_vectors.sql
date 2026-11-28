CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

-- Exact search is fast enough for tens of thousands of chunks and keeps filtered recall exact
ALTER TABLE chunks ADD COLUMN embedding public.vector(384);
