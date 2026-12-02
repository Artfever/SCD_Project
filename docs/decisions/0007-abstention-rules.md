# 0007. What the verdict engine does when evidence or a score is missing

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review)
- **Context:** The description gives the gates and thresholds but not what happens when a scorer
  abstains, when evidence is retrieved but never cited, or when the build effort is unknown.
- **Options:** (1) Treat a missing score as 0, (2) leave it out and rescale the weights, (3) refuse
  to decide when it is one of the five floor dimensions.
- **Decision:** Option 3 for demand, competition, differentiation, feasibility and risk; option 2
  for learning only. Only evidence that a score cites counts towards the evidence gate. No effort
  estimate also means `INSUFFICIENT_EVIDENCE`.
- **Why:** A GO needs every floor to be checked, and calling GO on a bad idea is worse than not
  deciding (guide section 10). Scoring a gap as 0 would invent a judgement the scorer refused to
  make. Retrieval always returns something, so counting uncited results would pass the gate on
  unrelated cards.
- **Cost:** With a weak scoring model many ideas end as `INSUFFICIENT_EVIDENCE`.
- **AI use:** Drafted by Claude Code. Checked against the code and the measurements on 2026-12-02.
