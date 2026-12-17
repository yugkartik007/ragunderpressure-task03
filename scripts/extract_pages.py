"""Run the simple NCERT Biology PDF text extractor."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag_under_pressure.extraction.pdf import (  # noqa: E402
    ExtractionError,
    extract_documents,
    write_passages_jsonl,
)
from src.rag_under_pressure.output import check_output  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=ROOT / "NCERT_RAG_DATA")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "manifest.json")
    parser.add_argument("--pages", type=Path, default=ROOT / "data" / "pages.jsonl")
    parser.add_argument("--document-id", help="Extract one official document ID, for example kebo108")
    parser.add_argument("--output", type=Path, default=ROOT / "generated" / "passages.jsonl")
    args = parser.parse_args(argv)
    try:
        output = check_output(ROOT, args.output, args.manifest, args.pages)
        if output.is_relative_to(args.dataset_root.resolve()):
            parser.error("Output must be outside the source dataset.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        result = extract_documents(args.dataset_root, args.manifest, args.pages, args.document_id)
        write_passages_jsonl(result.passages, output)
    except (ExtractionError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Documents processed: {result.documents_processed}")
    print(f"Physical PDF pages inspected: {result.physical_pages_inspected}")
    print(f"Pages with extractable text: {len(result.passages)}")
    print(f"Pages without extractable text: {len(result.empty_pages)}")
    print(f"Passages written: {len(result.passages)}")
    print("Extraction failures: 0")
    for empty in result.empty_pages:
        print(f"No extractable text: {empty['page_id']}")
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
