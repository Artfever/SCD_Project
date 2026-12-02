# 0008. How a score combines the model with computed features

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review)
- **Context:** Each score must combine numbers computed from the knowledge base with the scoring
  model's judgment, and an invalid answer must be retried and then fall back.
- **Options:** (1) Only pass the features to the model, (2) blend a feature score with the model's
  score, (3) use the feature score alone when the model fails, or give up on that dimension.
- **Decision:** The model sees the features, and the result is 0.7 of its score plus 0.3 of the
  feature score. When the model abstains, the dimension abstains. When it gives no valid answer,
  the feature score is used, labelled `features-fallback@v1`, with confidence at most 0.4.
- **Why:** The blend keeps a weak model from contradicting plain counts. The capped confidence
  means a verdict resting only on fallbacks rarely becomes a GO.
- **Cost:** The 0.7 is a choice, not a measurement. It was not tested: the tuning on the labelled set (#33) changed the thresholds only, so the weight has not been checked against the labelled verdicts.
- **AI use:** Drafted by Claude Code. Checked against the code and the measurements on 2026-12-02.
