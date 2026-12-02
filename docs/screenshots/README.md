# Screenshot checklist

Add each image here with a one-line caption. The report ([draft](../report.md)) refers to them.

| Screenshot | Owner |
| --- | --- |
| Protected main and a pull request with required checks (done: 27a shows the Required checks; a pull request page showing "Review required" is still to take while signed in) | Taha |
| The merge-conflict pull request | Both |
| A green and a failing GitHub Actions run (done: 28, 29) | Taha |
| A green and a failing Jenkins run | Artfever |
| All pods running | Artfever |
| A rollout and a rollback | Artfever |
| The NetworkPolicy test | Artfever |
| Interface: profile, Discover results, verdict card, challenge, what-if version 2, INSUFFICIENT EVIDENCE (done: 18 to 24b) | Taha |
| A trace, the dashboard and a drift report (done: 25, 26) | Taha |
| Retrieval result and fine-tuning comparison | Artfever |

## Taken

### 07-retrieval

Retrieval evaluation on 22 queries over 1,607 cards: hybrid search with reranking has the best recall@5, MRR@10 and nDCG@10. The queries are still an AI draft to be checked.

![07-retrieval](07-retrieval.png)

### 08a-jenkins-builds

Jenkins job `deliver`: builds 1 and 2 passed, build 3 failed. Times are in the container's time zone (UTC).

![08a-jenkins-builds](08a-jenkins-builds.png)

### 08-jenkins-green

Jenkins build 2: the smoke test reaches every service and the NetworkPolicy test passes.

![08-jenkins-green](08-jenkins-green.png)

### 09-jenkins-failing

Jenkins build 3, run from a temporary branch whose gateway never became ready: the deployment times out, later stages are skipped and the rollback runs.

![09-jenkins-failing](09-jenkins-failing.png)

### 10-pods

All pods of namespace `idea-validator`; completed pods are CronJob and backfill runs.

![10-pods](10-pods.png)

### 11-top

Node and pod resource use with the fine-tuned model served (the model container, 273 MiB, is generating).

![11-top](11-top.png)

### 12-netpol

NetworkPolicy test: only the tool layer reaches the internet, and the UI reaches only the gateway.

![12-netpol](12-netpol.png)

### 13-rollout

A deliberately broken gateway release (image that does not exist): the new pod never starts and the old pod keeps serving.

![13-rollout](13-rollout.png)

### 14-rollback

Rollback of that release with `scripts/rollback.sh`.

![14-rollback](14-rollback.png)

### 05a-colab-loss-epoch1

Second training run on a Colab T4: validation loss 0.500 after epoch 1.

![05a-colab-loss-epoch1](05a-colab-loss-epoch1.png)

### 05b-colab-loss-epoch2

Validation loss 0.480 after epoch 2, the lowest, so this model is kept.

![05b-colab-loss-epoch2](05b-colab-loss-epoch2.png)

### 05c-colab-loss-epoch3

Validation loss 0.521 after epoch 3: it starts to rise.

![05c-colab-loss-epoch3](05c-colab-loss-epoch3.png)

### 05d-colab-loss-epoch4

Validation loss 0.599 after epoch 4, and the end of the run: 17.9 minutes.

![05d-colab-loss-epoch4](05d-colab-loss-epoch4.png)

### 06a-colab-comparison-test

Base and second trained model on the 86 hand-checked test rows (Colab GPU).

![06a-colab-comparison-test](06a-colab-comparison-test.png)

### 06b-colab-comparison-irrelevant

The same models on 30 rows with unrelated evidence: the trained model abstains on none.

![06b-colab-comparison-irrelevant](06b-colab-comparison-irrelevant.png)

### 15-evaluation-final

Evaluation of the whole system on the 24 labelled ideas (final run): agreement 25%, no GO for an idea judged NO-GO, all behaviour checks passed.

![15-evaluation-final](15-evaluation-final.png)

### 16-labelled-set

Both members labelled all 24 ideas and agreed on every verdict after resolving the disagreements.

![16-labelled-set](16-labelled-set.png)

### 17-model-release

The fine-tuned model published as a GitHub release with its checksums.

![17-model-release](17-model-release.png)

### 18-ui-profile

The saved profile of a demo student.

![18-ui-profile](18-ui-profile.png)

### 19-ui-discover-results

A Discover run with its live events, one ranked idea, three dropped in the debate, and a request for approval because the token budget would be exceeded. Idea titles taken from complaint sentences read poorly.

![19-ui-discover-results](19-ui-discover-results.png)

### 20-ui-verdict-card

A verdict card (PIVOT): four gates, six scores with evidence ids, confidence, stability, what would make it GO and the penalties from objections.

![20-ui-verdict-card](20-ui-verdict-card.png)

### 21-ui-challenge

After a challenge: the critic removed the claim for Demand and pain, so the verdict is INSUFFICIENT_EVIDENCE.

![21-ui-challenge](21-ui-challenge.png)

### 22a-ui-what-would-make-go

The suggestion under "What would make this GO?".

![22a-ui-what-would-make-go](22a-ui-what-would-make-go.png)

### 22b-ui-what-if-version-2

Version 2 of the same idea after applying that suggestion: still PIVOT, now held back by Competition.

![22b-ui-what-if-version-2](22b-ui-what-if-version-2.png)

### 23-ui-insufficient-evidence

INSUFFICIENT_EVIDENCE with what was missing: one independent source and one platform.

![23-ui-insufficient-evidence](23-ui-insufficient-evidence.png)

### 24-ui-history

History of the demo student's ideas.

![24-ui-history](24-ui-history.png)

### 24b-ui-compare

Two ideas compared side by side.

![24b-ui-compare](24b-ui-compare.png)

### 25-ui-trace

The trace of the Discover run (top part).

![25-ui-trace](25-ui-trace.png)

### 26-ui-dashboard-drift

Dashboard and a new drift report. The figures add up all runs kept on the cluster, including tests. The cache hit rate is wrong: only hits are recorded, so it shows 100%.

![26-ui-dashboard-drift](26-ui-dashboard-drift.png)
### 27a-merge-conflict-pr

Pull request #80 after #78 was merged: GitHub reports conflicts in README.md and cannot merge.

![27a-merge-conflict-pr](27a-merge-conflict-pr.png)

### 27b-merge-conflict-markers

Merging main into the branch: Git stops with a conflict and marks both versions of the paragraph.

![27b-merge-conflict-markers](27b-merge-conflict-markers.png)

### 27c-merge-conflict-resolved

The resolved merge commit: one paragraph with the open points of both sides.

![27c-merge-conflict-resolved](27c-merge-conflict-resolved.png)

### 28-actions-green

A green pr-checks run: pull request #75, all jobs passed in 2 min 16 s.

![28-actions-green](28-actions-green.png)

### 29-actions-failing

A failing pr-checks run: pull request #70, lint-and-type failed while the other jobs passed.

![29-actions-failing](29-actions-failing.png)

### 30-github-pr-reviewed

A merged pull request with its description, the review requested from the other member and the approval of TahaSohail-Goat. It was captured without signing in, so it does not show the required-check labels; see 27a.

![30-github-pr-reviewed](30-github-pr-reviewed.png)
