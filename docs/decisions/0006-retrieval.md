# 0006. Hybrid search with weighted keywords and a second-opinion reranker

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review)
- **Context:** The knowledge base needs hybrid search with reranking, measured on at least 20
  queries, inside about 1.3 GB of memory and without internet access.
- **Options:** (1) keyword only, (2) vector only, (3) fused keyword and vector, (4) option 3 with
  the reranker deciding the order, (5) option 3 with the reranker order fused with the hybrid order.
- **Decision:** Option 5. Embeddings `BAAI/bge-small-en-v1.5`, reranker
  `Xenova/ms-marco-MiniLM-L-6-v2`, both ONNX on CPU. Keyword matches are weighted by word rarity.
- **Why:** Measured on 22 queries over 1,607 cards (2026-11-28):

  | Variant | recall@5 | recall@10 | MRR@10 | nDCG@10 |
  | --- | --- | --- | --- | --- |
  | Keyword, `ts_rank_cd` only (first attempt) | 0.170 | 0.220 | 0.324 | 0.208 |
  | Keyword, weighted by rarity | 0.540 | 0.658 | 0.713 | 0.590 |
  | Vector | 0.619 | 0.848 | 0.798 | 0.739 |
  | Hybrid | 0.733 | 0.814 | 0.837 | 0.755 |
  | Hybrid, reranker decides | 0.613 | 0.767 | 0.824 | 0.707 |
  | **Hybrid, reranker order fused (chosen)** | **0.746** | **0.817** | **0.861** | **0.776** |

- **Cost:** Two models in the image and in memory. Vector search alone has higher recall@10.
- **Limits:** The variants were chosen on the same 22 queries used to report them, and the gap
  between the best ones is small. Queries and relevance judgements were drafted by AI from the pooled
  results and were reviewed against the cards on 2026-12-02: the cards listed for 19 of the 22 queries match them; q09, q13 and q18 each list cards that match only loosely (for example q09 asks to plan meals and two of its three cards are about ordering groceries). The judgements were not changed because that would change the measured table; the course asks for hand-written queries, so the numbers are optimistic for those three Muhammad Shaheer confirmed the judgements on 2026-12-02.
- **Update 2026-12-04:** The queries were drafted by an AI and then reworded by the members (q01 to q11 by Muhammad
  Shaheer, q12 to q22 by Taha Sohail, as reported by Muhammad Shaheer on 2026-12-04). They keep
  the draft's topics, and the relevant cards are those picked for the draft, so they are **not
  hand-written** and that course requirement is not met.
  Remeasured with the new texts (the table above is the draft's):

  | Variant | recall@5 | recall@10 | MRR@10 | nDCG@10 |
  | --- | --- | --- | --- | --- |
  | Keyword | 0.445 | 0.635 | 0.672 | 0.535 |
  | Vector | 0.655 | 0.809 | 0.818 | 0.709 |
  | Hybrid | 0.710 | 0.795 | 0.788 | 0.718 |
  | Hybrid with reranking (used) | 0.699 | 0.796 | 0.885 | 0.763 |

  The chosen variant is kept: best MRR@10 and nDCG@10, though no longer the best recall@5.
- **AI use:** Implemented, measured and drafted by Claude Code.
