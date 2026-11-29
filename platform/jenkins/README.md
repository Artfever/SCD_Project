# Jenkins

Delivers merged code to the local cluster and runs nightly.

```powershell
.\scripts\lab.ps1 delivery
```

This starts the cluster, then Jenkins (1.5 GB limit) and a registry. Jenkins is at
<http://127.0.0.1:8090>, user `admin`, password in `platform/jenkins/.env` (generated, git-ignored).
The job `deliver` is created from `casc.yaml`; the kubeconfig is a Jenkins credential generated into
`secrets/` (git-ignored).

First run (2026-11-28, branch `ci/5-jenkins`): success in about 10 minutes, with Jenkins using
680 MiB. `scripts/rollback.sh` was run by hand and worked; the pipeline's own failure path has not
been triggered yet.

Stages: build and tag by commit SHA, push to the registry, pull into the cluster, deploy, smoke and
NetworkPolicy tests, nightly evaluation once `k8s/eval-job.yaml` exists (#29). A failure after the
deployment started rolls every deployment back.

- Jenkins polls GitHub every two minutes; webhooks cannot reach a laptop.
- It builds `main`. For a trial run of another branch set `DELIVERY_BRANCH` in `.env` and rerun
  `up.ps1`.
- Jenkins can control the host's Docker through the mounted socket. Do not expose it to a network.
