# Screenshot checklist

Add each image here with a one-line caption. The report ([draft](../report.md)) refers to them.

| Screenshot | Owner |
| --- | --- |
| Protected main and a pull request with required checks | Taha |
| The merge-conflict pull request | Both |
| A green and a failing GitHub Actions run | Taha |
| A green and a failing Jenkins run | Artfever |
| All pods running | Artfever |
| A rollout and a rollback | Artfever |
| The NetworkPolicy test | Artfever |
| Interface: profile, Discover results, verdict card, challenge, what-if version 2, INSUFFICIENT EVIDENCE | Taha |
| A trace, the dashboard and a drift report | Taha |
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

All pods of namespace `idea-validator`; completed pods are CronJob runs.

![10-pods](10-pods.png)

### 11-top

Node and pod resource use while idle, with the base model loaded.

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
