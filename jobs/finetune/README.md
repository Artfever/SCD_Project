# M10t Fine-tuning pipeline

Owner: `Artfever`. Issues #24, #25, #27. Offline; no container. Model weights are never committed.

**State:** the dataset tool is ready. No dataset, training script or comparison exists yet.

## Dataset (#24)

Needs the knowledge base with cards, and the scorer pointed at the model that drafts labels (the
guide says a hosted model; set `MODEL_URL`, or `FALLBACK_URL` with a key).

```bash
cd jobs/finetune
python -m src.dataset draft --ideas 85 --delay 4 --ideas-file hard_ideas.jsonl   # paced, resumable
python -m src.dataset review --reviewer <your-name>   # check rows by hand, correct scores
python -m src.dataset report               # rows, checked rows, coverage of dimensions and levels
python -m src.dataset split --input data/drafts.jsonl --out data      # train.jsonl, test.jsonl
```

- Ideas are cards sampled across topics. Evidence comes from other cards, never the idea itself.
- Feasibility, learning and risk carry features computed by the validators' own code, as in
  production. Feasibility and learning are judged for one of six sample students.
- `hard_ideas.jsonl` holds 22 hand-written risky or oversized ideas (AI-drafted, check them), because
  sampled products rarely score low on risk or feasibility. None comes from the labelled set.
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

### Scoring in a spreadsheet

Instead of `review`, rows can be scored in Excel (declined hand-written ideas included):

```bash
python -m src.sheet export --out data/review.xlsx          # needs the knowledge base and scorer
# fill YOUR SCORE, save, close the file
python -m src.sheet import --out data/review.xlsx --reviewer <your-name>
```

Only rows with a score filled in are marked as checked. The export never overwrites a spreadsheet,
and the import keeps a copy of the data as it was (`drafts.before-import.jsonl`).

## Data

| File | Content |
| --- | --- |
| `data/drafts.jsonl` | All 367 labelled rows |
| `data/train.jsonl` | 281 rows |
| `data/test.jsonl` | 86 rows from ideas that are not in the training part |

Labels were drafted by `gemini-3.5-flash-lite` and then scored by `Artfever` in a spreadsheet; every
row is marked as checked on that basis. Where the person kept the model's score and wrote a sentence
used on many rows, the model's own reason was kept. 17 hand-written ideas the model declined carry
the person's score, evidence and reason.

**Limits:** every score level appears, but not in every dimension (for example no demand score of 4
or 5, and learning only 2 and 3). Evidence text is public product descriptions with their ids.
