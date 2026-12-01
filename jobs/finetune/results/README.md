# Measured results

Every number comes from the files in this folder. Remake a table with
`python -m src.train report <files>` from `jobs/finetune`.

The second model's Q5_K_M file is the one served.

## First model (trained on `data/train.jsonl`)

Trained on a Colab T4 (`colab-t4/settings.json`): 257 rows, 24 validation rows, 4 epochs in 12.4
minutes. Validation loss by epoch: 0.533, 0.510, 0.554, 0.635, so the model of epoch 2 was kept and
later epochs memorised the data.

| Measure (86 hand-checked test rows) | Base, GPU | Trained, GPU | Base, CPU | Trained, CPU | Hosted |
| --- | --- | --- | --- | --- | --- |
| Inputs | no market features | no market features | no market features | no market features | with features |
| Usable score | 0.035 | 1.0 | 0.43 | 1.0 | 0.802 |
| Mean absolute error (0 to 5) | 1.667 | 0.756 | 1.622 | 0.895 | 0.739 |
| Within 1 point | 0.333 | 0.802 | 0.432 | 0.733 | 0.826 |
| Valid JSON | 0.663 | 1.0 | 1.0 | 1.0 | 1.0 |
| Real evidence ids | 0.502 | 1.0 | 1.0 | 1.0 | 1.0 |
| Abstained although a score was expected | 0.628 | 0.0 | 0.488 | 0.0 | 0.081 |
| Seconds per score | 5.3 | 7.5 | 9.2 | 7.3 | 1.1 |

- **GPU:** Colab, full precision, no enforced format. **CPU:** the Q4_K_M GGUF in llama.cpp on 4
  threads with the schema the scoring service sends. **Hosted:** `gemini-3.5-flash-lite`.
- The error is measured on rows that got a score, so columns with few usable scores are not
  comparable (the base model on GPU scored 3 rows).
- Simple guesses without a model on the same rows: the median training score of each dimension has
  an error of 0.884 and is within 1 point on 0.814. The trained model beats it only slightly.
- **The hosted column is favoured:** the labels started as drafts of that model, which the person
  then corrected, and its inputs here include features the other columns lack.
- On 30 rows with unrelated evidence the hosted model abstained on 0.567. The first trained model
  never abstained on the test rows and had no abstention in its training data.

### Where fine-tuning did not help

On differentiation the trained model's error (1.06 on GPU, 16 rows) is worse than the median guess
(0.75). Its training rows carried no features, although the rubric speaks of gaps and overlap that
the validators compute in production.

### CPU and GPU differ

The same weights gave the same score on 38 of 86 rows. Removing the enforced schema changed only 1
of 86 CPU scores (`cpu/tuned-unstructured.jsonl`, error 0.894), so the format is not the cause. The
4-bit compression was suspected; the second model was built in three sizes to test that.

## Second model (trained on `data/v2/train.jsonl`)

Rows now carry the features the validators send, and 41 training rows ask the model to abstain.
Trained on a Colab T4 (`v2/colab-t4/settings.json`): 312 rows, 28 validation rows, 4 epochs in 17.9
minutes. Validation loss by epoch: 0.500, 0.480, 0.521, 0.599, so the model of epoch 2 was kept.

86 hand-checked test rows (the labels of the first comparison, with features added):

| Measure | Base, GPU | Trained, GPU | Base, CPU | Q4_K_M | **Q5_K_M** | Q8_0 | Hosted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Usable score | 0.035 | 0.988 | 0.384 | 0.965 | **0.965** | 1.0 | 0.802 |
| Mean absolute error (0 to 5) | 1.667 | 0.8 | 1.697 | 1.024 | **0.795** | 0.895 | 0.739 |
| Within 1 point | 0.333 | 0.8 | 0.485 | 0.735 | **0.819** | 0.744 | 0.826 |
| Valid JSON | 0.907 | 1.0 | 1.0 | 1.0 | **1.0** | 1.0 | 1.0 |
| Real evidence ids | 0.78 | 1.0 | 1.0 | 1.0 | **1.0** | 1.0 | 1.0 |
| Abstained although a score was expected | 0.872 | 0.012 | 0.523 | 0.035 | **0.035** | 0.0 | 0.081 |
| Seconds per score | 5.3 | 7.7 | 9.0 | 7.6 | **8.9** | 12.4 | 1.1 |

30 rows with unrelated evidence, where the right answer is to abstain (labelled by the way they
were built, not checked by a person):

| Measure | Base, GPU | Trained, GPU | Base, CPU | Q4_K_M | **Q5_K_M** | Q8_0 | Hosted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Abstained | 0.9 | 0.0 | 0.967 | 0.567 | **0.6** | 0.367 | 0.567 |

- **GPU** and **Hosted** as above. **CPU:** llama.cpp on 4 threads with the enforced schema. "Base,
  CPU" is the 4-bit base file that Ollama provides.
- The median training score of each dimension, used as a guess without a model, has an error of
  0.884 and is within 1 point on 0.814.
- Seconds on the GPU, CPU and hosted routes are not comparable with each other.

### The size that is served: Q5_K_M

| | Base | Q4_K_M | Q5_K_M | Q8_0 |
| --- | --- | --- | --- | --- |
| File size | 986 MB | 986 MB | 1.13 GB | 1.65 GB |
| Peak memory of the container, MiB (file cache included) | 1815 | 1878 | 1353 | 1847 |

The model container may use 1792 MiB. Q5_K_M has the lowest error and was the only file whose peak
stayed under that limit (measured with a 3 GiB limit, `--parallel 1`, context 4096). The llama.cpp
log was not examined for why the 4-bit files hold about 600 MiB more of their own memory; weight
repacking for the CPU is the likely reason.

### How sure these numbers are

There are only 24 test ideas. Resampling whole ideas 10,000 times (95% intervals of the difference
in error, on rows both sides scored):

| Comparison | Difference | 95% interval |
| --- | --- | --- |
| Q4_K_M minus Q5_K_M | +0.24 | +0.03 to +0.48 |
| Q8_0 minus Q5_K_M | +0.08 | -0.10 to +0.28 |
| Q5_K_M minus median guess | -0.10 | -0.32 to +0.11 |
| Q5_K_M minus hosted | +0.06 | -0.14 to +0.25 |

So the trained model is **not clearly better than guessing the median score** of each dimension,
and Q5_K_M is not clearly better than Q8_0. The size was chosen by looking at these test rows, so
its 0.795 is probably a little optimistic.

### Where fine-tuning did not help

- **Differentiation:** the served model's error is 0.93 on 15 rows, the median guess 0.75 on 16.
  (On the GPU it equals the guess, 0.75.) **Learning** equals the guess (0.44).
- **Abstention:** the base model abstains on 0.967 of the unrelated rows and the trained one on 0.6.
  The base model also abstains on 0.523 of the rows that can be scored, so it is cautious rather
  than discerning. The training examples did not teach the difference reliably: at full precision
  the trained model abstained on none. For demand, a likely cause is that the training data has 36
  rows scored 0 (no source shows the problem) beside 11 abstentions, and the two look alike.
- The first model's weakness on differentiation without features (1.06 on the GPU) did shrink.

| Error per dimension | Median guess | First, GPU | Second, GPU | Second, Q5_K_M |
| --- | --- | --- | --- | --- |
| Demand and pain | 1.25 | 0.95 | 0.85 | 1.16 |
| Competition | 0.78 | 0.67 | 0.78 | 0.65 |
| Differentiation | 0.75 | 1.06 | 0.75 | 0.93 |
| Feasibility | 0.78 | 0.44 | 0.44 | 0.67 |
| Learning | 0.44 | 0.12 | 0.62 | 0.44 |
| Risk | 1.00 | 0.86 | 1.14 | 0.64 |

Each dimension has 8 to 20 rows, so single values move a lot by chance.

### CPU and GPU differ

The enforced schema is not the cause: without it Q5_K_M gave the same score on 85 of 86 test rows
and abstained on the same share of unrelated rows (`v2/cpu-q5-unstructured-*.jsonl`). Every size
differs from the full-precision GPU run: Q4_K_M and Q5_K_M give the same score on 39 of 86 rows,
Q8_0 on 50. Whether the compression or the different runtime is responsible was not isolated.
