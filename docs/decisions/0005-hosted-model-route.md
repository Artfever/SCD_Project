# 0005. Route to the hosted model

- **Status:** Open
- **Context:** The scorer falls back to a hosted model, but only the tool layer may reach the internet.
- **Options:** (1) Send model calls through M5, (2) a second, narrow egress rule for a model proxy.
- **Decision:** Not decided (issue #3). Suggested: option 2, an egress rule from the scorer to a
  small proxy that may reach only the chosen model host.
- **Why:** M5 fetches public pages with GET, robots.txt and a sanitiser. A model call is an
  authenticated POST with a different failure and cost profile, and would weaken those rules.
- **Cost:** One more narrow NetworkPolicy exception to explain, and the invariant "only M5
  reaches the internet" must be reworded. If that is not acceptable, run without a hosted model
  in the cluster and compare it offline only (#27).
- **AI use:** Drafted by Claude Code. Options and numbers still to be checked by both members.
