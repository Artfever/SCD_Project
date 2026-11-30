"""Train, merge and evaluate the scoring model (Guide sections 6.2 and 6.3). Needs a GPU to train.

python -m src.train train    --data data --out out
python -m src.train evaluate --data data/test.jsonl --out out/eval-base.jsonl
python -m src.train evaluate --data data/test.jsonl --adapter out/adapter --out out/eval-tuned.jsonl
python -m src.train merge    --adapter out/adapter --out out/merged
python -m src.train report   out/eval-base.jsonl out/eval-tuned.jsonl

The heavy libraries are imported inside the functions that need them (colab/requirements.txt).
"""

import argparse
import dataclasses
import hashlib
import json
import re
import sys
import time
from importlib import metadata
from pathlib import Path
from typing import Any

from src.dataset import Row, read_rows, write_rows

BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
VALIDATION_SHARE = 0.1
LIBRARIES = ("torch", "transformers", "peft", "trl", "datasets", "accelerate")


@dataclasses.dataclass(frozen=True)
class Settings:
    """Recorded with every run, as the guide asks."""

    model: str = BASE_MODEL
    rank: int = 16
    alpha: int = 32
    dropout: float = 0.05
    learning_rate: float = 2e-4
    epochs: float = 4
    batch_size: int = 4
    gradient_steps: int = 2
    # The context size of the model server: longer rows would lose their answer
    max_length: int = 4096
    seed: int = 7


def split_validation(
    rows: list[Row], share: float = VALIDATION_SHARE
) -> tuple[list[Row], list[Row]]:
    """Hold out whole ideas from the training data for the validation loss. Never the test set."""
    ideas = sorted(
        {row["idea_id"] for row in rows},
        key=lambda idea: hashlib.sha256(f"validation {idea}".encode()).hexdigest(),
    )
    held = set(ideas[: max(1, round(len(ideas) * share))]) if len(ideas) > 1 else set()
    return (
        [row for row in rows if row["idea_id"] not in held],
        [row for row in rows if row["idea_id"] in held],
    )


def example(row: Row) -> dict[str, Any]:
    """Prompt and completion, so that the loss counts the answer only."""
    return {"prompt": row["messages"][:2], "completion": row["messages"][2:3]}


def expected(row: Row) -> Row:
    answer: Row = json.loads(row["messages"][2]["content"])
    return answer


def target(row: Row) -> float | None:
    """The score a model should give, or None when it should abstain."""
    answer = expected(row)
    return None if answer.get("abstain") else float(answer["score"])


def usable(rows: list[Row]) -> list[Row]:
    """Rows to evaluate on: checked by a person, or labelled by the way they were built."""
    return [row for row in rows if row["checked"] or row.get("by_construction")]


def given_ids(row: Row) -> set[str]:
    return set(re.findall(r"^\[([^\]\n]+)\] ", row["messages"][1]["content"], re.MULTILINE))


def judge(row: Row, output: str) -> dict[str, Any]:
    """Rate one model output the way the scoring service would read it."""
    result: dict[str, Any] = {
        "valid_json": False,
        "abstained": False,
        "score": None,
        "cited": 0,
        "real": 0,
    }
    start, end = output.find("{"), output.rfind("}")
    try:
        answer = json.loads(output[start : end + 1]) if 0 <= start < end else None
    except json.JSONDecodeError:
        answer = None
    if not isinstance(answer, dict):
        return result
    result["valid_json"] = True
    ids = answer.get("evidence_ids")
    cited = [str(i).strip("[] ") for i in ids] if isinstance(ids, list) else []
    result["cited"] = len(cited)
    result["real"] = sum(i in given_ids(row) for i in cited)
    score = answer.get("score")
    if answer.get("abstain") is True:
        result["abstained"] = True
    elif isinstance(score, int | float) and not isinstance(score, bool) and 0 <= score <= 5:
        # The service only accepts a score whose citations are all real
        if cited and result["real"] == len(cited):
            result["score"] = float(score)
    return result


def metrics(records: list[Row]) -> dict[str, float | int | None]:
    """The comparison table of the guide: agreement, valid JSON, real ids, latency.

    Rows without an expected score are those where the right answer is to abstain.
    """
    scorable = [r for r in records if r["expected"] is not None]
    unscorable = [r for r in records if r["expected"] is None]
    scored = [r for r in scorable if r["score"] is not None]
    errors = [abs(r["score"] - r["expected"]) for r in scored]
    cited = sum(r["cited"] for r in records)

    def share(count: float, total: int) -> float | None:
        return round(count / total, 3) if total else None

    return {
        "examples": len(records),
        "usable_score": share(len(scored), len(scorable)),
        "mean_absolute_error": share(sum(errors), len(errors)),
        "within_1_point": share(sum(e <= 1 for e in errors), len(errors)),
        "valid_json": share(sum(r["valid_json"] for r in records), len(records)),
        "real_evidence_ids": share(sum(r["real"] for r in records), cited),
        "abstained_wrongly": share(sum(r["abstained"] for r in scorable), len(scorable)),
        "abstained_rightly": share(sum(r["abstained"] for r in unscorable), len(unscorable)),
        "seconds_per_score": share(sum(r["seconds"] for r in records), len(records)),
    }


def _versions() -> dict[str, str]:
    return {name: metadata.version(name) for name in LIBRARIES}


def _load(model: str, dtype: str = "auto") -> tuple[Any, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    gpu = torch.cuda.is_available()
    chosen = (torch.float16 if gpu else torch.float32) if dtype == "auto" else getattr(torch, dtype)
    tokenizer = AutoTokenizer.from_pretrained(model)
    loaded = AutoModelForCausalLM.from_pretrained(model, dtype=chosen)
    return loaded.to("cuda" if gpu else "cpu"), tokenizer


def train(data: Path, out: Path, settings: Settings) -> Row:
    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    rows = read_rows(data / "train.jsonl")
    if not rows:
        raise SystemExit(f"no training rows in {data / 'train.jsonl'}")
    training, validation = split_validation(rows)
    model, tokenizer = _load(settings.model)
    gpu = torch.cuda.is_available()
    arguments = SFTConfig(
        output_dir=str(out / "checkpoints"),
        num_train_epochs=settings.epochs,
        per_device_train_batch_size=settings.batch_size,
        per_device_eval_batch_size=settings.batch_size,
        gradient_accumulation_steps=settings.gradient_steps,
        learning_rate=settings.learning_rate,
        max_length=settings.max_length,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        logging_steps=5,
        # T4 supports 16-bit but not bfloat16
        fp16=gpu,
        bf16=False,
        gradient_checkpointing=gpu,
        report_to="none",
        seed=settings.seed,
    )
    trainer = SFTTrainer(
        model=model,
        args=arguments,
        train_dataset=Dataset.from_list([example(row) for row in training]),
        eval_dataset=Dataset.from_list([example(row) for row in validation]),
        processing_class=tokenizer,
        peft_config=LoraConfig(
            r=settings.rank,
            lora_alpha=settings.alpha,
            lora_dropout=settings.dropout,
            target_modules="all-linear",
            task_type="CAUSAL_LM",
        ),
    )
    result = trainer.train()
    trainer.save_model(str(out / "adapter"))
    tokenizer.save_pretrained(str(out / "adapter"))
    record: Row = {
        "settings": dataclasses.asdict(settings),
        "libraries": _versions(),
        "device": torch.cuda.get_device_name(0) if gpu else "cpu",
        "train_rows": len(training),
        "validation_rows": len(validation),
        "data_sha256": hashlib.sha256((data / "train.jsonl").read_bytes()).hexdigest(),
        "train_loss": result.training_loss,
        "history": [
            entry for entry in trainer.state.log_history if "eval_loss" in entry or "loss" in entry
        ],
        "minutes": round(result.metrics["train_runtime"] / 60, 1),
    }
    (out / "settings.json").write_text(json.dumps(record, indent=2) + "\n", "utf-8")
    return record


def evaluate(
    data: Path, out: Path, model_name: str, adapter: Path | None, limit: int, new_tokens: int
) -> dict[str, float | int | None]:
    """Let one model answer every test row and keep what it said."""
    import torch

    rows = usable(read_rows(data))
    rows = rows[:limit] if limit else rows
    # Full precision, so that 16-bit overflow cannot distort either side of the comparison
    model, tokenizer = _load(model_name, "float32")
    if adapter is not None:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(adapter))
    model.eval()
    records = []
    for row in rows:
        inputs = tokenizer.apply_chat_template(
            row["messages"][:2], add_generation_prompt=True, return_tensors="pt", return_dict=True
        ).to(model.device)
        started = time.perf_counter()
        with torch.no_grad():
            generated = model.generate(
                **inputs,
                max_new_tokens=new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
            )
        seconds = time.perf_counter() - started
        output = tokenizer.decode(
            generated[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )
        records.append(
            judge(row, output)
            | {
                "idea_id": row["idea_id"],
                "dimension": row["dimension"],
                "expected": target(row),
                "seconds": round(seconds, 3),
                "output": output,
            }
        )
    write_rows(out, records)
    return metrics(records)


def merge(model_name: str, adapter: Path, out: Path) -> None:
    """Fold the adapter into the base model, ready for GGUF conversion."""
    from peft import PeftModel

    model, tokenizer = _load(model_name, "float16")
    merged = PeftModel.from_pretrained(model, str(adapter)).merge_and_unload()
    merged.save_pretrained(str(out))
    tokenizer.save_pretrained(str(out))


def report(paths: list[Path]) -> str:
    """One table, one column per evaluated model."""
    results = {path.stem: metrics(read_rows(path)) for path in paths}
    names = list(results)
    lines = ["| Measure | " + " | ".join(names) + " |", "| --- |" + " --- |" * len(names)]
    for measure in next(iter(results.values())):
        values = " | ".join(
            "-" if results[n][measure] is None else str(results[n][measure]) for n in names
        )
        lines.append(f"| {measure} | {values} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser("train")
    training.add_argument("--data", type=Path, default=Path("data"))
    training.add_argument("--out", type=Path, default=Path("out"))
    for field in dataclasses.fields(Settings):
        training.add_argument(
            f"--{field.name.replace('_', '-')}", type=type(field.default), default=field.default
        )
    evaluating = commands.add_parser("evaluate")
    evaluating.add_argument("--data", type=Path, default=Path("data/test.jsonl"))
    evaluating.add_argument("--out", type=Path, required=True)
    evaluating.add_argument("--model", default=BASE_MODEL)
    evaluating.add_argument("--adapter", type=Path)
    evaluating.add_argument("--limit", type=int, default=0)
    evaluating.add_argument("--new-tokens", type=int, default=400)
    merging = commands.add_parser("merge")
    merging.add_argument("--model", default=BASE_MODEL)
    merging.add_argument("--adapter", type=Path, required=True)
    merging.add_argument("--out", type=Path, required=True)
    reporting = commands.add_parser("report")
    reporting.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args(argv)

    if args.command == "train":
        chosen = {f.name: getattr(args, f.name) for f in dataclasses.fields(Settings)}
        record = train(args.data, args.out, Settings(**chosen))
        print(json.dumps({k: record[k] for k in ("device", "train_loss", "minutes")}))
    elif args.command == "evaluate":
        result = evaluate(
            args.data, args.out, args.model, args.adapter, args.limit, args.new_tokens
        )
        print(json.dumps(result))
    elif args.command == "merge":
        merge(args.model, args.adapter, args.out)
        print(f"merged model in {args.out}")
    else:
        print(report(args.files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
