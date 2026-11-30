# Measured results

Every number comes from the files in this folder. Remake a table with
`python -m src.train report <files>` from `jobs/finetune`.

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
4-bit compression is the likely one; the second model is built in three sizes to test that.
