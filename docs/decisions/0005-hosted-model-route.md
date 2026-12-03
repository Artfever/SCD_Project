# 0005. Route to the hosted model

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review); option 1 is built and its fallback was checked on the cluster
- **Context:** The scorer falls back to a hosted model, but only the tool layer may reach the internet.
- **Options:** (1) Send model calls through M5, (2) a second, narrow egress rule for a model proxy.
- **Decision:** Option 1. M5 offers `POST /v1/chat/completions` for one configured model and holds
  its key; the scorer uses it as its fallback. Option 2 was suggested earlier and is not used.
- **Why:** The specification lets only M5 reach the internet, and option 2 would need a second
  exception to that rule. The route stays separate from page fetching: one address, one model, only
  listed request fields, no response details passed on.
- **Cost:** M5 now serves two kinds of traffic, page fetches and model calls, with different rules,
  timeouts and counters. Prompts leave the cluster when the fallback is used.
- **Added 2026-12-04 (issue #119):** In the model overlay the Ideator also uses this route to word
  titles and descriptions of generated ideas. It sends a public complaint, the niche, the project
  shape, and the student's available hours and skills, no name or address. The Skeptic does not use
  it: that would send the title of a student's own idea out of the cluster, and because the critic
  accepts an objection by its words, model wording could change a score and with it a verdict.
  Nothing is sent without the `hosted-model` secret.
- **AI use:** Drafted by Claude Code. Checked against the code and the measurements on 2026-12-02.
