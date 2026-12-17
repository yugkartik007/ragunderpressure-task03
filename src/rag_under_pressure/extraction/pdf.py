"""Extract one text passage per physical PDF page using official Page IDs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pymupdf


CORPUS_VERSION = "ncert-bio-v1"


class ExtractionError(ValueError):
    """The source metadata or a PDF cannot be used safely for extraction."""


@dataclass
class ExtractionResult:
    passages: list[dict]
    empty_pages: list[dict]
    documents_processed: int
    physical_pages_inspected: int


def _read_manifest(path: Path) -> list[dict]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ExtractionError(f"Cannot read public manifest {path}: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("corpus_version") != CORPUS_VERSION:
        raise ExtractionError(f"Public manifest {path} must use corpus version {CORPUS_VERSION}.")
    documents = manifest.get("documents")
    if not isinstance(documents, list) or not documents:
        raise ExtractionError(f"Public manifest {path} has no documents.")
    seen: set[str] = set()
    for index, document in enumerate(documents, start=1):
        if not isinstance(document, dict):
            raise ExtractionError(f"Document {index} in {path} must be an object.")
        required = {"document_id", "class", "chapter_number", "relative_path", "sha256", "physical_page_count"}
        missing = required - document.keys()
        if missing:
            raise ExtractionError(f"Document {index} in {path} is missing {sorted(missing)}.")
        document_id = document["document_id"]
        if not isinstance(document_id, str) or not document_id.strip() or document_id in seen:
            raise ExtractionError(f"Invalid or duplicate document ID {document_id!r} in {path}.")
        seen.add(document_id)
        if type(document["class"]) is not int or document["class"] not in (11, 12):
            raise ExtractionError(f"Invalid class for document {document_id}.")
        if type(document["chapter_number"]) is not int or document["chapter_number"] < 1:
            raise ExtractionError(f"Invalid chapter number for document {document_id}.")
        if type(document["physical_page_count"]) is not int or document["physical_page_count"] < 1:
            raise ExtractionError(f"Invalid physical page count for document {document_id}.")
        checksum = document["sha256"]
        if not isinstance(checksum, str) or len(checksum) != 64 or any(c not in "0123456789abcdef" for c in checksum):
            raise ExtractionError(f"Invalid SHA-256 checksum for document {document_id}.")
    return documents


def _read_pages(path: Path, documents: list[dict]) -> dict[tuple[str, int], str]:
    by_document = {document["document_id"]: document for document in documents}
    page_ids: set[str] = set()
    lookup: dict[tuple[str, int], str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ExtractionError(f"Cannot read official Page ID registry {path}: {exc}") from exc
    if not lines:
        raise ExtractionError(f"Official Page ID registry {path} is empty.")
    for line_number, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ExtractionError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
        if not isinstance(record, dict):
            raise ExtractionError(f"Page record at {path}:{line_number} must be an object.")
        document_id = record.get("document_id")
        page_number = record.get("physical_page_number")
        page_id = record.get("page_id")
        if not isinstance(document_id, str):
            raise ExtractionError(f"Invalid document_id at {path}:{line_number}.")
        document = by_document.get(document_id)
        if document is None:
            raise ExtractionError(f"Unknown document ID {document_id!r} at {path}:{line_number}.")
        if type(page_number) is not int or not 1 <= page_number <= document["physical_page_count"]:
            raise ExtractionError(f"Invalid physical page number for {document_id} at {path}:{line_number}.")
        # Validate the published ID's format, then retain the value read from the registry.
        expected = (
            f"{CORPUS_VERSION}-C{document['class']}-BIO-CH{document['chapter_number']:02d}"
            f"-{document_id}-P{page_number:04d}"
        )
        if page_id != expected:
            raise ExtractionError(f"Invalid or unknown official Page ID {page_id!r} at {path}:{line_number}.")
        key = (document_id, page_number)
        if page_id in page_ids or key in lookup:
            raise ExtractionError(f"Duplicate Page ID or physical page at {path}:{line_number}.")
        page_ids.add(page_id)
        lookup[key] = page_id
    for document in documents:
        document_id = document["document_id"]
        for page_number in range(1, document["physical_page_count"] + 1):
            if (document_id, page_number) not in lookup:
                raise ExtractionError(f"Missing official Page ID for {document_id} physical page {page_number} in {path}.")
    return lookup


def _pdf_path(dataset_root: Path, relative_path: str) -> Path:
    if not isinstance(relative_path, str):
        raise ExtractionError(f"Invalid PDF relative path {relative_path!r}.")
    parts = Path(relative_path).parts
    if len(parts) < 2 or parts[0] != dataset_root.name or ".." in parts:
        raise ExtractionError(f"PDF path {relative_path!r} must be inside {dataset_root.name}/.")
    pdf_path = dataset_root.joinpath(*parts[1:])
    if not pdf_path.resolve().is_relative_to(dataset_root.resolve()):
        raise ExtractionError(f"PDF path escapes the dataset directory: {relative_path!r}.")
    return pdf_path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_documents(
    dataset_root: Path,
    manifest_path: Path,
    pages_path: Path,
    document_id: str | None = None,
) -> ExtractionResult:
    """Return passages and empty-page reports in manifest and PDF page order."""
    dataset_root = Path(dataset_root)
    documents = _read_manifest(Path(manifest_path))
    page_lookup = _read_pages(Path(pages_path), documents)
    if document_id is not None:
        selected = [document for document in documents if document["document_id"] == document_id]
        if not selected:
            raise ExtractionError(f"Unknown document ID {document_id!r} in public manifest.")
        documents = selected

    passages: list[dict] = []
    empty_pages: list[dict] = []
    inspected = 0
    for document in documents:
        current_id = document["document_id"]
        pdf_path = _pdf_path(dataset_root, document["relative_path"])
        if not pdf_path.is_file():
            raise ExtractionError(f"Missing PDF for {current_id}: {pdf_path}")
        try:
            checksum = _sha256(pdf_path)
        except OSError as exc:
            raise ExtractionError(f"Cannot read PDF for {current_id}: {pdf_path}: {exc}") from exc
        if checksum != document["sha256"]:
            raise ExtractionError(f"Modified PDF for {current_id}: SHA-256 differs from public manifest: {pdf_path}")
        try:
            with pymupdf.open(pdf_path) as pdf:
                if not pdf.is_pdf or pdf.needs_pass:
                    raise ExtractionError(f"PDF for {current_id} is invalid or password protected: {pdf_path}")
                if len(pdf) != document["physical_page_count"]:
                    raise ExtractionError(
                        f"Physical page count for {current_id} differs from public manifest: "
                        f"expected {document['physical_page_count']}, found {len(pdf)}."
                    )
                for zero_based_page in range(len(pdf)):
                    physical_number = zero_based_page + 1
                    page_id = page_lookup[(current_id, physical_number)]
                    try:
                        text = pdf[zero_based_page].get_text("text").strip()
                    except Exception as exc:
                        raise ExtractionError(
                            f"Text extraction failed for {current_id} physical page {physical_number} "
                            f"({page_id}): {exc}"
                        ) from exc
                    inspected += 1
                    if not text:
                        empty_pages.append({
                            "document_id": current_id,
                            "physical_page_number": physical_number,
                            "page_id": page_id,
                        })
                        continue
                    passages.append({
                        "passage_id": f"passage-{page_id}-001",
                        "document_id": current_id,
                        "physical_page_number": physical_number,
                        "text": text,
                        "source_page_ids": [page_id],
                    })
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError(f"Cannot open or process PDF for {current_id}: {pdf_path}: {exc}") from exc

    return ExtractionResult(passages, empty_pages, len(documents), inspected)


def write_passages_jsonl(passages: list[dict], output_path: Path) -> None:
    """Write deterministic UTF-8 JSONL; callers should use a local ignored path."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for passage in passages:
            stream.write(json.dumps(passage, ensure_ascii=False, separators=(",", ":")) + "\n")
