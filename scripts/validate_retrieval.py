"""Validate contributor passage JSONL and optional ranked-result JSONL."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag_under_pressure.retrieval.schema import (  # noqa: E402
    ContractError,
    load_jsonl,
    load_official_metadata,
    validate_passages,
    validate_rankings,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passages", type=Path, required=True, help="Extracted or contributor passage JSONL")
    parser.add_argument("--results", type=Path, help="Ranked results JSONL; omit to check passages only")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "manifest.json")
    parser.add_argument("--pages", type=Path, default=ROOT / "data" / "pages.jsonl")
    args = parser.parse_args(argv)
    try:
        documents, pages = load_official_metadata(args.manifest, args.pages)
        passages_by_id = validate_passages(load_jsonl(args.passages), documents, pages)
        if args.results is not None:
            rankings = validate_rankings(load_jsonl(args.results), passages_by_id)
    except ContractError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Valid passages: {len(passages_by_id)}")
    if args.results is not None:
        print(f"Valid ranked results: {len(rankings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
