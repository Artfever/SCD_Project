# Example requests and responses

Captured on 2026-11-28 from the services running on Kubernetes, with 546 cards loaded (so search
results are only loosely related) and the untrained base model behind the scorer. Use them to build
and test modules without a GPU or a cluster. `scorer-score-illustrative.json`, `student-profile.json`
and `trace.json` are invented.

| File | Endpoint |
| --- | --- |
| `kb-search.json` | `POST kb:8000/search` |
| `kb-card.json` | `GET kb:8000/cards/{id}` |
| `kb-stats.json` | `GET kb:8000/stats` |
| `scorer-score.json` | `POST scorer:8000/score` (the model abstained) |
| `scorer-abstain.json` | `POST scorer:8000/score` without evidence |
| `analyst-niches.json` | `GET analyst:8000/niches` (first two, last three months) |
| `analyst-gaps.json` | `GET analyst:8000/gaps` (first three) |
| `verdict.json` | Verdict record: the worked example (Project 5.4), produced by the engine |
| `student-profile.json` | A student profile |
| `trace.json` | Two trace records |

The shapes are defined by the schemas one folder up, and `contracts/tests` checks them.
