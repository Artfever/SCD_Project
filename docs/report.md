# Idea Generator with Go / No-Go: project report

*Drafted with AI help from the code and measurements in this repository (see the AI-usage log).*

CS4032 Software Construction and Development. Members: Muhammad Shaheer (24I-3063, `Artfever`) and Taha Sohail (24I-3165, `TahaSohail-Goat`).

## 1. Summary and changes from the course architecture

The system helps a student choose a project. It keeps a searchable map of public ideas and
products, proposes ideas that fit a profile (Discover) and judges an idea the student brings
(Validate). A verdict is `GO`, `PIVOT`, `NO-GO` or `INSUFFICIENT_EVIDENCE`, with its evidence,
what would change it and how stable it is.

Two rules shape the design. No language model decides a verdict: models give scores that cite
evidence, and plain code decides. Only the tool layer reaches the internet, enforced by
NetworkPolicy.

| Change from the course architecture | Reason |
| --- | --- |
| pgvector inside Postgres as the vector store | One service less on a 24 GB laptop (record 0001) |
| Four scorers in one service with four endpoints | One image; they still run in parallel with own rubrics |
| Feasibility scorer also scores Learning | Both depend only on the profile |
| Missing scores give INSUFFICIENT_EVIDENCE, not zero | A false GO is the worse error (record 0007) |
| Own metrics page instead of Prometheus and Grafana | Two containers less (record 0003) |
| Sources are Hacker News, GitHub and DEV.to, not YC, Product Hunt or Reddit | Three sources with open APIs |
| Idea agents and critic decide by rules; only the Ideator's titles and descriptions may be worded by a model | Repeatable and testable without a model; no student's own idea is sent for wording |
| A suggested score change is applied only to an idea the student rewrites | The scorers judge text, so a target score cannot be applied by itself |

## 2. Modules and architecture

```mermaid
flowchart TB
    user([Student]) --> ui[M1 Web UI] --> gw[M1 Gateway]
    gw --> orch[M3 Orchestrator]
    orch <--> profile[M2 Profile and cache]
    orch --> ideation[M8 Idea generators]
    orch --> analyst[M7 Niche analyst]
    orch --> validators[M9 Validators]
    validators --> scorer[M10 Scoring model]
    scorer --> verdict[M11 Verdict engine]
    verdict --> critic[M12 Critic and guardrails]
    ideation & analyst & validators <--> kb[(M6 Knowledge base)]
    ingestion[M6i Ingestion] --> kb
    scouts[M4 Scouts] --> ingestion
    scouts <--> tools[M5 Tool layer]
    tools <--> net([Public sources])
    orch -. traces .-> ops[M13 AgenticOps]
```

Figure 1. Solid arrows are requests and data; the dotted arrow is telemetry to M13.

| Module | What it does here |
| --- | --- |
| M1 UI and gateway | React app with a live agent graph, charts of the verdict and 3D views that fall back to a still picture (screenshots 18 to 26 and 31 to 34), and a chat view for Validate; the only public API: login, rate limits, input rail, live events |
| M2 Profile and cache | Postgres tables and Redis for verdicts and retrieval; cache keys carry profile, rubric and weight versions |
| M3 Orchestrator | Validate and Discover as state machines: parallel agents, retries, budgets, approvals, re-run only what changed (new hours rerun feasibility alone), replay; the scorers' calls and tokens show while they run |
| M4 Scouts, M5 Tools | Collect from Hacker News, GitHub and DEV.to through one controlled exit, which also caps the pages and model tokens of a run |
| M6, M6i Knowledge base and ingestion | Idea cards, hybrid search with reranking, evidence ids |
| M7 Analyst | Niches, monthly trends and gaps |
| M8 Idea generators | Ideator, Gap Analyst and Skeptic; rules choose the ideas and objections, the model overlay lets a hosted model word generated ideas, objections stay templates; every idea cites its gap evidence |
| M9 Validators | Four scorers that compute features, ask the model and cite evidence or abstain |
| M10, M10t Scoring model | Rubric scoring with schema validation and fallback |
| M11 Verdict engine | Fixed rules, no model |
| M12 Critic | Claim check by word matching (no model), input rail, injection defence, approval rule |
| M13 AgenticOps | Traces, budgets, registry, evaluation, drift, dashboard |
| M14 Platform | GitHub Actions, Jenkins, one image per module, Kubernetes |

## 3. Verdict design

**Gates, in order:** evidence (at least 3 independent cards on 2 platforms, counting only cited
evidence), feasibility (estimated hours within available hours), risk (no legal or safety
blocker), duplicate (no product with the same core features unless Differentiation is at least 3).
The first failed gate decides.

**Score:** weighted sum scaled to 0 to 100, weights by goal.

| Goal | Demand | Compet. | Differ. | Feasib. | Risk | Learn. |
| --- | --- | --- | --- | --- | --- | --- |
| Startup | 25 | 20 | 20 | 15 | 15 | 5 |
| Portfolio | 15 | 15 | 15 | 25 | 10 | 20 |
| Course project | 10 | 10 | 15 | 35 | 10 | 20 |

**Thresholds:** T_go 60, T_no 50, floor 1.0 on the first five dimensions (the project's starting
values were 70, 50 and 1.5; see the tuning results below). **Confidence:**
`0.7 * mean dimension confidence + 0.3 * min(1, sources / 5)`; below 0.5 the system abstains.
**Challenge:** each objection the critic accepts lowers that score by 0.5 (at most 1.0) and its
confidence by 0.1. **Stability:** 14 runs (each weight ±20 %, least confident score ±1); any
change marks the verdict BORDERLINE. **Rubrics:** one versioned file per dimension with an anchor
and an example for every level.

**Why these weights.** We kept the presets of the course description and did not change them after
tuning (see below). A startup lives or dies by whether people want it and whether it can stand
next to rivals, so Demand (25), Competition (20) and Differentiation (20) carry most of the weight,
and Learning only 5. For a portfolio piece the work must be finished and must teach something, so
Feasibility rises to 25 and Learning to 20. A course project fails mainly when it is not finished
by the deadline, so Feasibility is 35 and Demand only 10. The weights are a judgment, not a
measurement; the engine therefore reports how stable each verdict is when they move by 20 %.

**Worked example** with the starting values T_go 70 and floor 1.5 (Portfolio; scores 3.5, 2.0, 3.0, 4.0, 3.5, 4.5; all gates pass). The weighted
sum is 352.5, so the score is 70.5: `GO`. Lowering the Feasibility weight by 20 % gives 69.87,
`PIVOT`, so the card says BORDERLINE. Raising Competition to 3.0 gives 73.5, which stays `GO`
under the same change (73.07). The unit tests assert these numbers. With the tuned T_go of 60 the
first case is a GO in all 14 stability runs.

**Tuning results.** The labelled set has 24 ideas, drafted by an AI and then judged by both
members separately with a tool that hides the other's answer. They agreed on 14 at first (Cohen's
kappa 0.40) and settled the other 10 together: 11 GO, 6 PIVOT, 6 NO-GO, 1 INSUFFICIENT_EVIDENCE.
None of these ideas was used for training. The system ran each one through the public API (second
run, 20,445 cards; one idea was refused by the input rail, so 23 verdict requests). Rows are the
agreed verdict, columns the system:

| Before tuning (T_go 70, floor 1.5) | GO | PIVOT | NO-GO | INSUFFICIENT |
| --- | --- | --- | --- | --- |
| **GO** (11) | 0 | 5 | 2 | 4 |
| **PIVOT** (6) | 0 | 3 | 0 | 3 |
| **NO-GO** (5) | 0 | 0 | 4 | 1 |
| **INSUFFICIENT_EVIDENCE** (1) | 0 | 0 | 1 | 0 |

Agreement 30% (7 of 23), no GO at all.

| After tuning (T_go 60, floor 1.0) | GO | PIVOT | NO-GO | INSUFFICIENT |
| --- | --- | --- | --- | --- |
| **GO** (11) | 3 | 2 | 2 | 4 |
| **PIVOT** (6) | 1 | 2 | 0 | 3 |
| **NO-GO** (5) | 0 | 0 | 4 | 1 |
| **INSUFFICIENT_EVIDENCE** (1) | 0 | 0 | 1 | 0 |

Agreement 39% (9 of 23). **False GO** (GO where the members said NO-GO): 0 before, 0 after. The
members judged 11 of 24 ideas GO while the starting threshold never produced one.

**How far to trust it.** The values were chosen on the same 23 ideas, so 39% is optimistic. Leaving
each idea out in turn, tuning on the other 22 and judging the one left out, the thresholds-only
tuning scores 30% (no gain). The full tool chose T_go 60, T_no 50 and floor 1.0 in 21 of 23
rounds, and also proposes moving 5 weight points between dimensions in each goal; thresholds and
weights together score 39% held out, but the
moves point in opposite directions for two goals (7 to 8 ideas each), so the weights were **not**
changed. The gain from tuning is therefore not proven; the larger problem is that the system
answers INSUFFICIENT_EVIDENCE for 8 of 24 ideas, mostly where evidence is missing, not where the
score is close to a threshold.

**Agreement with the labels, whole system** (three runs of the same 24 ideas):

| Run | Cards | Thresholds | Agreement | INSUFFICIENT_EVIDENCE |
| --- | --- | --- | --- | --- |
| 1 | 9,322 | 70 and 1.5 | 4 of 24 (17%) | 15 |
| 2 | 20,445 | 70 and 1.5 | 7 of 24 (29%) | 8 |
| 3 (final) | 26,304 | 60 and 1.0 | 6 of 24 (25%) | 8 |

Run 3 followed a second collection that completed the older GitHub and DEV.to months, and used the
tuned thresholds and the short-input fix. Never a GO for an idea judged NO-GO. One GO matched and
one GO was given for an idea judged PIVOT. Of the 17 ideas judged GO or PIVOT, 3 matched, 6 were
held back as INSUFFICIENT_EVIDENCE and 8 got another verdict. A difference of one or two ideas
between runs is within noise: the set has 24 ideas, so neither the extra cards after run 2 nor the
tuning is shown to help. Run 3 checks of tools used, evidence cited and budget kept passed on 23 of
23 ideas, and the injection test on 2 of 2.

## 4. Knowledge base

**Sources and cards** (snapshot of 2026-12-01, the previous 24 months, from official APIs through
the tool layer):

| Source | Cards |
| --- | --- |
| Hacker News | 6,277 |
| GitHub | 10,852 |
| DEV.to | 9,174 |
| Total | 26,303 (391 seen in more than one place, 1,835 with a complaint sentence) |

The first evaluation ran on 9,322 cards (12 months). Doubling the history raised the agreement of the
whole system with the members' verdicts from 17% to 29% (section 3; the niche analysis was refreshed
too); completing the older GitHub and DEV.to months (26,304 cards) did not raise it further. The
first collection of those two sources had stopped early because the tool layer ran out of memory;
its cache is now bounded by size (`docs/resource-budget.md`).

**Retrieval** (22 queries over 1,607 cards). The queries were drafted by an AI and then reworded by the members (q01 to q11 by Muhammad
Shaheer, q12 to q22 by Taha Sohail, as reported by Muhammad Shaheer on 2026-12-04). They keep
the draft's topics, and the relevant cards are those picked for the draft, so they are **not
hand-written** and that course requirement is not met.
The cards were read against the draft queries on 2026-12-02; q09, q13 and q18 match only loosely.

| Variant | recall@5 | recall@10 | MRR@10 | nDCG@10 |
| --- | --- | --- | --- | --- |
| Keyword | 0.445 | 0.635 | 0.672 | 0.535 |
| Vector | 0.655 | 0.809 | 0.818 | 0.709 |
| Hybrid | 0.710 | 0.795 | 0.788 | 0.718 |
| Hybrid with reranking (used) | 0.699 | 0.796 | 0.885 | 0.763 |

With the reworded texts, reranking has the best MRR@10 and nDCG@10, plain hybrid search the best
recall@5 and vector search the best recall@10. Keyword search lost the most (recall@5 from 0.540
to 0.445), as the longer wording shares fewer exact words with the cards.

CI fails when hybrid or reranked search falls more than 0.02 below this baseline.

## 5. Fine-tuning

The scoring model is `Qwen2.5-1.5B-Instruct` with a LoRA adapter, merged and served on the CPU by
llama.cpp beside the scorer. All numbers and the files behind them are in
[jobs/finetune/results](../jobs/finetune/results/README.md).

**Data.** 367 rows (idea, rubric, evidence, score, reason, cited ids) were drafted by
`gemini-3.5-flash-lite` and then scored by a team member in a spreadsheet: 281 for training and 86
for testing, split by idea. The second training set adds the features that the validators send and
41 rows whose right answer is to abstain, for 340 training rows (59 of them not checked by a
person). 30 further rows show unrelated evidence for test ideas; their label follows from how they
were built.

**Training.** LoRA on all linear layers (rank 16, alpha 32, dropout 0.05), 4 epochs, batch 4 with
2 accumulation steps, learning rate 2e-4, seed 7, on a Colab T4: 17.9 minutes. Validation loss was
lowest after epoch 2 (0.480) and rose afterwards, so that model was kept.

**Comparison** on the 86 test rows. Base and trained models run as the cluster serves them (CPU,
4 threads, enforced JSON schema); the served file is the trained Q5_K_M.

| Measure | Base | Trained (Q5_K_M) | Hosted |
| --- | --- | --- | --- |
| Usable score | 38% | 97% | 80% |
| Mean absolute error (0 to 5) | 1.70 | 0.80 | 0.74 |
| Within 1 point | 49% | 82% | 83% |
| Valid JSON | 100% | 100% | 100% |
| Real evidence ids | 100% | 100% | 100% |
| Abstained although a score was expected | 52% | 3.5% | 8% |
| Abstained on unrelated evidence (30 rows) | 97% | 60% | 57% |
| Seconds per score | 9.0 | 8.9 | 1.1 |
| Money per score | none (own hardware) | none (own hardware) | none on the free tier (500 requests a day) |

The error of a model counts only the rows it scored, so the base model's error rests on far fewer
rows. Without the enforced schema, at full precision on a GPU, the base model gave a usable score
on 3.5% of the rows (valid JSON 91%, real ids 78%).

**Size.** Q5_K_M was served because it had the lowest error (Q4_K_M 1.02, Q8_0 0.90) and was the
only size whose peak memory in our measurement (1,353 MiB) stayed under the container's limit of
1,792 MiB.

**Where fine-tuning did not help.** On differentiation the served model's error (0.93) is worse
than guessing the median score of the training data (0.75), and on learning it only equals the
guess (0.44). On unrelated evidence it abstains less often than the base model (60% against 97%),
although the base model also abstains on half of the rows that can be scored. The abstention
examples did not teach the difference reliably: the same weights at full precision never abstained
on those 30 rows.

**Abstentions on the real requests.** The 72 scoring requests of 12 sample ideas on the cluster were
also sent to the hosted model with the scorer's own rules. The trained model abstained on 11 of 72
and scored all six dimensions for 5 ideas; the hosted model abstained on 46 of 72 (at least 24 of
them answers with a score but no evidence id) and scored all six for none. So the abstentions come
mostly from thin evidence, not from the small model being too cautious.

**How much to trust this.** There are 24 test ideas. Over all dimensions the served model's error
(0.80) is not clearly better than the median guess (0.88; the 95% interval of the difference,
resampling ideas, is -0.32 to +0.11). The hosted model is favoured, because the labels began as its
drafts. The file size was chosen on the test rows. One member's judgment is the reference.

## 6. AgenticOps results

Built: a trace record per agent step, tool and model call; replay of a stored run from recorded
answers; caps on steps, tokens, pages and cost with approval before going over; a registry of
prompts, rubrics and rules by version and hash; a dashboard (cost per verdict, latency per agent,
cache hit rate, fallbacks, approvals, blocked injections); a drift report; an evaluation Job.

Behaviour tests run the real services end to end and show: invalid model output never reaches a
verdict; a model timeout degrades to a marked fallback; an empty source gives
INSUFFICIENT_EVIDENCE with no invented score and no model call; a poisoned page never reaches a
model and is counted.

**Run on the cluster** (2026-12-01): 12 sample ideas that are not in the labelled set, one student
profile, 9,322 cards, the fine-tuned model of section 5.

| Verdict | Ideas | Reason |
| --- | --- | --- |
| GO | 0 | |
| PIVOT | 2 | score below the GO threshold |
| NO-GO | 2 | score below the NO-GO threshold |
| INSUFFICIENT_EVIDENCE | 8 | 2 failed the evidence gate (one platform only), 6 had a dimension without a score |

The scorer abstained on 11 of 72 dimension scores: differentiation 6 of 12, competition 3,
feasibility 1, risk 1, demand and learning none. Only 5 ideas had a complete set of scores; the
verdict needs the first five dimensions (Learning may be missing, and it never was). In the one abstaining idea that was inspected, the retrieved
cards were mostly about something else.

| Measure (median per run) | Value |
| --- | --- |
| Time to a verdict, 9 runs on an otherwise idle cluster | 81 s (68 to 93 s) |
| Tokens, steps | 23,228 tokens, 8 steps |
| Cost at the configured estimate price (nothing was charged) | 0.0116 USD |
| Model call, including the wait for the one request slot (72 calls) | 34 s (longest 82 s) |
| Knowledge base search (132 calls) | 5.8 s |
| Verdict engine, critic | 4 ms, 6 ms |

All 72 model calls were answered by the local model without a retry or fallback; 2 knowledge base
searches timed out. The model server uses 4 threads on a node with 4 CPUs, which probably slows the
other services while it generates. In a separate check with the local model made unreachable, the
hosted fallback answered through the tool layer.

A running validation is in screenshot 34, a trace of a Discover run in screenshot 25, and the dashboard with a
drift report in screenshot 26. The interface only presents what the services return: it computes no verdict.

## 7. Platform

**Pipeline:** GitHub Actions on every pull request (lint, types, unit, contract and end-to-end
tests, UI tests, retrieval gate, image build and scan, manifest validation, repository rules),
all required on `main`. Jenkins polls `main`, builds images tagged by commit SHA, pushes, deploys,
smoke tests, tests the NetworkPolicy, rolls back on failure and runs the evaluation nightly.

**Kubernetes:** namespace `idea-validator`; Deployments with probes, non-root users, requests and
limits; Postgres StatefulSet; CronJobs for scouts, ingestion, analysis and drift; ConfigMaps for
rules, budgets, rubrics and prompts; Secrets generated at deploy; autoscaler on the gateway;
default-deny NetworkPolicy with internet access only for the tool layer; rolling updates (the
orchestrator and agentops use Recreate because of in-memory run state and a single-writer volume).

**Requests and limits.** Measured with `kubectl top` every 10 seconds while three validations ran at
once on the 7 GiB node (`docs/resource-budget.md` has every run). Requests were set from the first
measurements and raised or lowered after each failure:

| Container | Peak memory | Request / limit |
| --- | --- | --- |
| model server (5-bit file) | 1,005 MiB (base file); 273 MiB working set generating | 1,024 / 1,792 Mi |
| knowledge base | 443 MiB at 9,251 cards; 527 MiB at 26,303 cards | 576 / 1,280 Mi |
| profile | 136 MiB | 128 / 256 Mi |
| analyst | 113 MiB | 256 / 768 Mi |
| gateway | 73 MiB | 96 / 192 Mi |
| tool layer | 45 MiB normally | 96 / 256 Mi |
| every other service | 39 to 50 MiB | 64 to 192 Mi |

Three failures led to changes: eight concurrent searches killed the knowledge base (`OOMKilled`),
so model inference is serialised and the CPU limit doubled; the model server's prompt cache grew to
its limit and is now off; and a 24-month card collection killed the tool layer, so its cache is
bounded by size and its limit is 256 Mi. A slow keyword query (8.8 s, now 89 ms) had made
Postgres fail its health check. The node used about 5.9 of 7.2 GiB, no container restarted in the
final run, and the model server, which answers one request at a time, is the bottleneck: a
validation takes about 2 minutes alone and about 6 with three at once.

## 8. Known limits and next steps

- Evidence relevance, duplicate detection and claim checks compare words, so they miss negation
  and paraphrase and can accept a loosely related card.
- Effort estimates and risk rules are hand-written, English only and not calibrated.
- A GO, PIVOT or NO-GO verdict is still uncommon: one abstaining dimension out of the first five is
  enough for INSUFFICIENT_EVIDENCE, which was the answer for 8 of 12 sample ideas (section 6) and for 8 of 24 labelled ideas
  (section 3).
- The scoring model rests on 340 training rows judged mostly by one person, and is not clearly
  better than guessing the median score (section 5).
- Without a model server (the base deployment), the scorer abstains.
- Run state is in memory: a restart loses unfinished runs.
- Calls of the Ideator, Skeptic and critic appear in the progress view only when their step ends.
- Changes of 5 December (per-run caps, live calls, model readiness probe, Redis rollout) are covered
  by automated tests or manifest checks and were not tried on the cluster.
- Cards from a deep search arrive only at the next ingestion.
- The input rail is pattern based.
- The screenshots were taken before the fixes of 3 December. 18 and 31 show hours without the team
  size (168 instead of 336). 22b was made when "Apply" appended a note to the idea, which could
  stop cards from counting as evidence; this is the likely reason it ends INSUFFICIENT_EVIDENCE.
- Without the hosted model (or its daily quota) generated titles and descriptions come from
  templates and read poorly; screenshot 19 was made that way.
- The dashboard's cache hit rate was wrong until 3 December (issue #103): a trace record was written
  only for a cache hit, so the rate showed 100 % whenever there was any. Lookups that miss are now
  traced, but the rate on the dashboard (screenshot 26) still includes the older runs, so it is too high.

**Next steps.** (1) Bring the share of `INSUFFICIENT_EVIDENCE` down, since it is the largest
source of disagreement: retrieve evidence more precisely for each dimension, so that fewer
dimensions end without a score. (2) Grow the labelled set beyond 24 ideas, so a change of
threshold or weight can be shown to help or not. (3) Add hand-checked training rows for
differentiation and for abstaining on unrelated evidence, where the model did not help. (4) Replace
word matching by embedding similarity in the relevance, duplicate and claim checks. (5) Keep run
state in Redis so that a restart does not lose unfinished runs.

## Decision records and AI use

Records 0001 to 0009 in `docs/decisions/`. AI help is logged in `docs/ai-usage-log.md`.
Contribution table: `docs/contribution-table.md`.
