# M10t Fine-tuning pipeline

Owner: `Artfever`. Issues #24, #25, #27. Offline; no container. Model weights are never committed.

**State:** the dataset tool is ready. No dataset, training script or comparison exists yet.

## Dataset (#24)

Needs the knowledge base with cards, and the scorer pointed at the model that drafts labels (the
guide says a hosted model; set `MODEL_URL`, or `FALLBACK_URL` with a key).

```bash
cd jobs/finetune
python -m src.dataset draft --ideas 60 --delay 6   # up to 360 rows, paced, resumable
python -m src.dataset review --reviewer <your-name>   # check rows by hand, correct scores
python -m src.dataset report               # rows, checked rows, coverage of dimensions and levels
python -m src.dataset split --input data/drafts.jsonl --out data      # train.jsonl, test.jsonl
```

- Ideas are cards sampled across topics. Evidence comes from other cards, never the idea itself.
- Feasibility and learning are drafted for one of six sample students, with features computed by
  the validators' own code, as in production.
- Abstentions are skipped and remembered in `drafts.abstained.txt`; failures are tried again on the
  next run. Draft more ideas than the minimum needs.
- Review offers the least checked dimension first. Only a person may mark a row as checked.
- Split is by idea. The test set holds hand-checked rows only.
- Pass `--exclude` with the card ids of the labelled verdict set (#32): those must never be trained on.

## Training (#25), not started

On a free GPU (Colab or Kaggle) with LoRA or QLoRA on a 1B to 3B model, once the checked data
exists. Then merge, convert to GGUF and load with `scripts/load_model.sh <file>`.

Trial on 2026-11-28 with the local `llama3.2:3b`: 24 requests gave 21 rows and no invalid
answer in 52 seconds. No score of 0 or 1 appeared, so cover the low levels with weak ideas or a
better labelling model. The trial rows were not committed.
