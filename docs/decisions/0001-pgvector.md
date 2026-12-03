# 0001. Keep vectors in Postgres with pgvector

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review)
- **Context:** The knowledge base needs hybrid search and the laptop has 24 GB of memory.
- **Options:** (1) pgvector with Postgres full-text search, (2) Qdrant, (3) another vector database.
- **Decision:** pgvector.
- **Why:** Keyword and vector search and metadata filters run in one service already required.
- **Cost:** Fewer search features than a dedicated vector database. Retrieval was measured on 22 queries (record 0006): vector search alone reached recall@10 0.809 and the hybrid with reranking 0.796, so a dedicated vector database was not needed for this corpus (1,607 cards in the evaluation, 26,303 in the cluster).
- **AI use:** Drafted by Claude Code. Checked against the code and the measurements on 2026-12-02.
