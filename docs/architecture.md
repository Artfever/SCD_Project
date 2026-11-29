# Architecture notes

The overview diagram is in the README. Changes from the course architecture are listed here for the
report.

| Change | Reason | Record |
| --- | --- | --- |
| Vector store is pgvector inside Postgres (proposed) | One service less on a 24 GB laptop | 0001 |
| The four scorers are one service with four endpoints | One image to run; the orchestrator still calls them in parallel, each with its own rubric, tools and output | contracts/API.md |
| The feasibility scorer also scores Learning | Both depend only on the student profile | contracts/API.md |
| A verdict record also carries its goal, facts and cited evidence | It can be shown, replayed and tuned on its own | contracts/API.md |
| Missing scores end as INSUFFICIENT_EVIDENCE, not as zero | Calling GO on a bad idea is the worse error | 0007 |
| A scorer without a model falls back to computed features at low confidence | The system stays usable and says so on each score | 0008 |
| Login tokens are signed by the gateway, accounts are kept by M2 | No session store, and any replica can check a token | 0009 |
| The orchestrator keeps run state in memory, one replica | Simple and enough here; finished results are stored in M2 | k8s/base/orchestrator.yaml |
