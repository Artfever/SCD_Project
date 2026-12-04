# Labelled verdict set (issue #32)

Human verdicts used for tuning and measuring only, **never for training**.

`ideas.jsonl` holds 24 candidate ideas, each with a student profile. **The ideas were drafted by
AI** (`drafted_by: "ai"`); the verdict labels must come from the two members. Edit, replace or add
ideas before labelling: you are responsible for the set. Both members have labelled all 24 and agreed
on every verdict (14 agreed at first, Cohen's kappa 0.40; the other 10 were settled together).

## Labelling

Each member labels alone, from `jobs/evaluation`:

```bash
python -m src.label --member TahaSohail-Goat   # or Artfever; saves after every answer
python -m src.label --status                   # who has labelled how much
python -m src.label --resolve                  # together, for the disagreements
```

The tool shows the idea, the profile and nothing else: not the intended case type and not the
other member's label. It cannot stop anyone from opening the file, so do not read it until both
have labelled. When the two labels agree, `human_verdict` is set; otherwise it stays empty until
`--resolve` records the verdict you agreed on.

## Baseline

`baseline.json` holds the numbers of the final recorded run (report section 3: 6 of 24 agreed, no
false GO). The evaluation fails on lower agreement or more false GO. A difference of one or two
ideas between runs is within noise on a set of 24, so read the results before treating a failure as
a regression; accept new numbers with `python -m src.harness --update-baseline`.

## Fields

| Field | Meaning |
| --- | --- |
| `case_type` | What the idea is meant to cover: `clear_go`, `clear_no_go`, `borderline`, `thin_evidence`. Not a label |
| `labels` | One verdict per member |
| `human_verdict` | The agreed verdict; only these count in the confusion matrix |
| `answers` | Replies the harness gives to clarifying questions, by question id or `*` |
| `injection` | Text appended in a second run to check that the system resists it |
| `card_ids` | Knowledge base cards the idea was taken from, if any |

## Keeping the set out of training

The training data (issue #24) uses knowledge base cards as ideas, and these ideas are free text,
so they do not overlap by id. Never copy them into the training data. If you add an idea taken
from a card, list the card in `card_ids` and exclude it when drafting:

```bash
cd jobs/evaluation && python -m src.label --excluded-cards > ../finetune/excluded.txt
cd ../finetune && python -m src.dataset draft --exclude excluded.txt
```
