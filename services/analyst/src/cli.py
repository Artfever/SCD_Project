"""Scheduled analysis (Kubernetes CronJob): `python -m src.cli`."""

import sys

import httpx2

from src.runner import knowledge_base, run


def main(client: httpx2.Client | None = None) -> int:
    try:
        summary = run(client or knowledge_base())
    except httpx2.HTTPError as error:
        print(f"knowledge base failed: {error}", file=sys.stderr)
        return 1
    print(summary.model_dump_json())
    return 0 if summary.niches else 1


if __name__ == "__main__":
    sys.exit(main())
