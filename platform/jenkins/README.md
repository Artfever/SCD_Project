# Jenkins

Delivers merged code to the local cluster and runs nightly.

```powershell
.\scripts\lab.ps1 delivery
```

This starts the cluster, then Jenkins (1.5 GB limit) and a registry. Jenkins is at
<http://127.0.0.1:8090>, user `admin`, password in `platform/jenkins/.env` (generated, git-ignored).
The job `deliver` is created from `casc.yaml`; the kubeconfig is a Jenkins credential generated into
`secrets/` (git-ignored).

Runs recorded for the report:

| Build | Date | Branch | Result |
| --- | --- | --- | --- |
| 1 | 2026-11-28 | `ci/5-jenkins` | Success, about 10 minutes, Jenkins using 680 MiB |
| 2 | 2026-11-30 | `main` (7f0496a) | Success, about 5 minutes, 16 smoke and 10 network checks |
| 3 | 2026-11-30 | a temporary branch whose gateway never became ready | Failed in Deploy after 6 minutes and rolled back; the smoke test passed afterwards |

Build 3 showed that the first rollback script also moved deployments the release had not changed.
It now restores only what the release changed, to the revision that ran before.

Stages: build and tag by commit SHA, push to the registry, pull into the cluster, deploy, smoke and
NetworkPolicy tests, nightly evaluation once `k8s/eval-job.yaml` exists (#29). A failure after the
deployment started rolls every deployment back.

- Jenkins polls GitHub every two minutes; webhooks cannot reach a laptop.
- It builds `main`. For a trial run of another branch set `DELIVERY_BRANCH` in `.env` and rerun
  `up.ps1`.
- Jenkins can control the host's Docker through the mounted socket. Do not expose it to a network.
