# 0002. Serve the scoring model quantised on CPU

- **Status:** Accepted (TahaSohail-Goat, 2026-12-02; Artfever confirms in review)
- **Context:** M10 must run in its own container on Kubernetes. The local cluster has no GPU access.
- **Options:** (1) GGUF on CPU with llama.cpp, (2) GPU pass-through to minikube, (3) Ollama on the host.
- **Decision:** A 1B to 3B model as a GGUF file on CPU in the cluster. The first file was 4-bit. The served fine-tuned model is Q5_K_M (5-bit): it had the lowest error of the three sizes tried and the only one that stayed under the 1,792 MiB limit in our measurement (report section 5).
- **Why:** Keeps the whole system on Kubernetes with predictable memory.
- **Cost:** Slower scoring: 4 to 8 s per score with the 1.5B base model on 4 threads, 8.9 s per score for the served model (report section 5), so a validation takes about 2 minutes alone.
- **Measured:** about 920 MiB in Docker, 1.1 GiB in the cluster, 8 to 10 s per score
  (2026-11-28).
- **AI use:** Drafted by Claude Code. Checked against the code and the measurements on 2026-12-02.
