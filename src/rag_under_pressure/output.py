"""Protect local source data when writing passages or evaluation reports."""

from pathlib import Path


def check_output(root: Path, output: Path, *inputs: Path) -> Path:
    """Keep the original corpus protected even with custom input flags."""
    target = output.resolve()
    protected = (root / "data" / "manifest.json", root / "data" / "pages.jsonl", *inputs)
    if (
        target.is_relative_to((root / "NCERT_RAG_DATA").resolve())
        or any(target == path.resolve() for path in protected)
        or target.suffix.lower() == ".pdf"
        or (target.exists() and target.stat().st_nlink > 1)
    ):
        raise ValueError("Choose an output outside the dataset, inputs, PDFs and hard-linked files.")
    return target
