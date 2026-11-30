# M10t Fine-tuning pipeline

Owner: `Artfever`. Issues #24, #25, #27. Offline; no container. Model weights are never committed.

**State:** two models were trained and compared ([results](results/README.md)). The second one,
trained on `data/v2`, is served as a Q5_K_M file (`bash scripts/load_model.sh <file>`).

## Dataset (#24)

Needs the knowledge base with cards, the niche analyst, and the scorer pointed at the model that
drafts labels (the guide says a hosted model; set `MODEL_URL`, or `FALLBACK_URL` with a key).

```bash
cd jobs/finetune
python -m src.dataset draft --ideas 70 --delay 4 --file data/drafts-v2.jsonl \
    --exclude data/drafts.jsonl                    # paced, resumable, new ideas only
python -m src.dataset review --reviewer <your-name>   # check rows by hand, correct scores
python -m src.dataset report               # rows, checked rows, coverage of dimensions and levels
python -m src.dataset split --input data/drafts.jsonl --out data      # train.jsonl, test.jsonl
```

- Ideas are cards sampled across topics. The idea's own card is never its evidence.
- Evidence and features come from the validators' own code, so a row shows what the model is sent
  in production. Each idea is judged for one of six sample students.
- An abstention of the labelling model is kept as a row. A dimension for which the validators find
  no evidence is skipped: they abstain there without asking a model.
- `hard_ideas.jsonl` holds 22 hand-written risky or oversized ideas (AI-drafted, check them), used
  for the first set (`--ideas-file`). None comes from the labelled set.
- Failures are tried again on the next run.
- Review offers the least checked dimension first. Only a person may mark a row as checked.
- Split is by idea. The test set holds hand-checked rows only.
- Pass the card ids of the labelled verdict set (#32) to `--exclude`: those must never be trained
  on.

### The second set (`data/v2`)

```bash
python -m src.build --out data/v2        # knowledge base and analyst running
```

The first set had two faults that this one corrects: demand, competition and differentiation
rows carried no features although the validators send them, and no row asked the model to
abstain.

- The 367 hand-checked rows keep their labels. Market rows gain the features computed from the
  same evidence.
- The test ideas are unchanged, so both models are compared on the same 86 labels.
- Abstentions are a fifth of the training rows: some from the labelling model, some built by
  showing an idea another idea's evidence.
- `data/v2/irrelevant.jsonl` holds 30 such rows for the test ideas. Their label follows from how
  they were built; no person checked them.

### Scoring in a spreadsheet

Instead of `review`, rows can be scored in Excel (declined hand-written ideas included):

```bash
python -m src.sheet export --out data/review.xlsx          # needs the knowledge base and scorer
# fill YOUR SCORE, save, close the file
python -m src.sheet import --out data/review.xlsx --reviewer <your-name>
```

Only rows with a score filled in are marked as checked. The export never overwrites a spreadsheet,
and the import keeps a copy of the data as it was (`drafts.before-import.jsonl`).

## Training (#25)

Open [colab/train_scorer.ipynb](colab/train_scorer.ipynb) (trains on `data/v2`) in Google Colab,
choose a T4 GPU runtime and run all cells. The notebook checks out one commit, evaluates the base model on the test rows,
trains, evaluates again, merges the adapter, converts to Q4_K_M, Q5_K_M and Q8_0 GGUF files and
saves everything to the Drive folder `scd-scorer-v2`. Then load a file with
`bash scripts/load_model.sh <file>`.

To measure a GGUF file as the cluster would serve it, start a llama.cpp server with it and run
`python -m src.compare --data data/v2/test.jsonl --url http://127.0.0.1:8089/v1 --out <file>`.
The same command with `--key-env` measures a hosted model.

| Setting | Value |
| --- | --- |
| Base model | `Qwen/Qwen2.5-1.5B-Instruct` |
| Method | LoRA on all linear layers, rank 16, alpha 32, dropout 0.05 |
| Training | 4 epochs, batch 4 with 2 accumulation steps, learning rate 2e-4, seed 7, 16-bit mixed precision |
| Validation | whole ideas held out from `train.jsonl` (10%); the epoch with the lowest loss is kept |
| Loss | counts the answer only, not the prompt |

`out/settings.json` records the settings, library versions, GPU, data checksum and loss history of
a run. The same commands work on any machine with a GPU and `colab/requirements.txt`
(`python -m src.train --help`).

The scripts were tested on a CPU with a tiny test model (train, evaluate, merge, GGUF conversion,
load in the model server). That checks the code, not the quality of any result.

## Data

| File | Content |
| --- | --- |
| `data/drafts.jsonl` | All 367 labelled rows |
| `data/train.jsonl` | 281 rows |
| `data/test.jsonl` | 86 rows from ideas that are not in the training part |
| `data/drafts-v2.jsonl` | 30 further drafted rows (12 abstentions), none checked by a person |
| `data/v2/train.jsonl` | 340 rows: 281 checked, 59 unchecked; 41 ask to abstain (12 from the labelling model, 29 built) |
| `data/v2/test.jsonl` | The same 86 labels as `data/test.jsonl`, with features |
| `data/v2/irrelevant.jsonl` | 30 rows with unrelated evidence for test ideas, not person-checked |

Labels were drafted by `gemini-3.5-flash-lite` and then scored by `Artfever` in a spreadsheet; every
row is marked as checked on that basis. Where the person kept the model's score and wrote a sentence
used on many rows, the model's own reason was kept. 17 hand-written ideas the model declined carry
the person's score, evidence and reason.

**Limits:** every score level appears, but not in every dimension (for example no demand score of 4
or 5, and learning only 2 and 3). Evidence text is public product descriptions with their ids.
