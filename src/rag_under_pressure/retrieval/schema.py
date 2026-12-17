"""Validate passage provenance and ranked retrieval results.

This module defines an interface only. It does not retrieve or rank passages.
"""

from __future__ import annotations

import json
from pathlib import Path


CORPUS_VERSION = "ncert-bio-v1"


class ContractError(ValueError):
    """A JSONL record or official source reference breaks the retrieval contract."""


def load_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file of objects in its original order."""
    path = Path(path)
    try:
        # Unicode separators such as U+2028 are valid inside JSON strings.
        with path.open(encoding="utf-8") as stream:
            lines = stream.readlines()
    except (OSError, UnicodeError) as exc:
        raise ContractError(f"Cannot read JSONL file {path}: {exc}") from exc
    records: list[dict] = []
    for line_number, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ContractError(f"Invalid JSON at {path}:{line_number}: {exc.msg}") from exc
        if not isinstance(record, dict):
            raise ContractError(f"Record at {path}:{line_number} must be a JSON object.")
        records.append(record)
    return records


def load_official_metadata(
    manifest_path: Path, pages_path: Path
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Load and check the public corpus manifest and canonical Page ID registry."""
    manifest_path = Path(manifest_path)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"Cannot read public manifest {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("corpus_version") != CORPUS_VERSION:
        raise ContractError(f"Public manifest {manifest_path} must use corpus version {CORPUS_VERSION}.")
    entries = manifest.get("documents")
    if not isinstance(entries, list) or not entries:
        raise ContractError(f"Public manifest {manifest_path} has no documents.")

    documents: dict[str, dict] = {}
    for index, document in enumerate(entries, start=1):
        if not isinstance(document, dict):
            raise ContractError(f"Document {index} in {manifest_path} must be an object.")
        document_id = document.get("document_id")
        class_number = document.get("class")
        chapter_number = document.get("chapter_number")
        page_count = document.get("physical_page_count")
        if not isinstance(document_id, str) or not document_id.strip():
            raise ContractError(f"Document {index} in {manifest_path} has an invalid document_id.")
        if document_id in documents:
            raise ContractError(f"Duplicate document_id {document_id!r} in {manifest_path}.")
        if type(class_number) is not int or class_number not in (11, 12):
            raise ContractError(f"Document {document_id!r} has an invalid class.")
        if type(chapter_number) is not int or chapter_number < 1:
            raise ContractError(f"Document {document_id!r} has an invalid chapter_number.")
        if type(page_count) is not int or page_count < 1:
            raise ContractError(f"Document {document_id!r} has an invalid physical_page_count.")
        documents[document_id] = document

    pages: dict[str, dict] = {}
    page_positions: set[tuple[str, int]] = set()
    for line_number, page in enumerate(load_jsonl(pages_path), start=1):
        page_id = page.get("page_id")
        document_id = page.get("document_id")
        page_number = page.get("physical_page_number")
        if not isinstance(document_id, str):
            raise ContractError(f"Invalid document_id in page registry line {line_number}.")
        document = documents.get(document_id)
        if document is None:
            raise ContractError(f"Unknown document_id {document_id!r} in page registry line {line_number}.")
        if type(page_number) is not int or not 1 <= page_number <= document["physical_page_count"]:
            raise ContractError(f"Invalid physical_page_number in page registry line {line_number}.")
        expected_id = (
            f"{CORPUS_VERSION}-C{document['class']}-BIO-CH{document['chapter_number']:02d}"
            f"-{document_id}-P{page_number:04d}"
        )
        if page_id != expected_id:
            raise ContractError(f"Invalid canonical Page ID {page_id!r} in page registry line {line_number}.")
        position = (document_id, page_number)
        if page_id in pages or position in page_positions:
            raise ContractError(f"Duplicate Page ID or page position in page registry line {line_number}.")
        pages[page_id] = page
        page_positions.add(position)

    for document_id, document in documents.items():
        for page_number in range(1, document["physical_page_count"] + 1):
            if (document_id, page_number) not in page_positions:
                raise ContractError(
                    f"Missing canonical Page ID for {document_id} physical page {page_number}."
                )
    return documents, pages


def validate_passages(
    passages: list[dict], documents: dict[str, dict], pages: dict[str, dict]
) -> dict[str, dict]:
    """Check source metadata and return passages keyed by unique passage ID."""
    by_id: dict[str, dict] = {}
    for index, passage in enumerate(passages, start=1):
        if not isinstance(passage, dict):
            raise ContractError(f"Passage record {index} must be an object.")
        passage_id = passage.get("passage_id")
        if not isinstance(passage_id, str) or not passage_id.strip():
            raise ContractError(f"Passage record {index} has an empty or invalid passage_id.")
        if passage_id in by_id:
            raise ContractError(f"Duplicate passage_id {passage_id!r} at passage record {index}.")
        document_id = passage.get("document_id")
        if not isinstance(document_id, str) or document_id not in documents:
            raise ContractError(f"Passage {passage_id!r} references unknown document_id {document_id!r}.")
        value = passage.get("text")
        if not isinstance(value, str) or not value.strip():
            raise ContractError(f"Passage {passage_id!r} has empty or invalid text.")
        source_ids = passage.get("source_page_ids")
        if not isinstance(source_ids, list) or not 1 <= len(source_ids) <= 2:
            raise ContractError(f"Passage {passage_id!r} must cite one or two source Page IDs.")
        page_numbers: list[int] = []
        for source_id in source_ids:
            if not isinstance(source_id, str) or source_id not in pages:
                raise ContractError(f"Passage {passage_id!r} cites unknown canonical Page ID {source_id!r}.")
            source_page = pages[source_id]
            if source_page["document_id"] != document_id:
                raise ContractError(
                    f"Passage {passage_id!r} cites Page ID {source_id!r} from another document."
                )
            page_numbers.append(source_page["physical_page_number"])
        if len(page_numbers) == 2 and page_numbers[1] != page_numbers[0] + 1:
            raise ContractError(
                f"Passage {passage_id!r} must cite two adjacent pages in source-page order."
            )
        physical_page_number = passage.get("physical_page_number")
        if "physical_page_number" in passage and (
            type(physical_page_number) is not int or physical_page_number != page_numbers[0]
        ):
            raise ContractError(
                f"Passage {passage_id!r} has physical_page_number inconsistent with its first Page ID."
            )
        by_id[passage_id] = passage
    return by_id


def validate_rankings(results: list[dict], passages_by_id: dict[str, dict]) -> list[dict]:
    """Check ranked result records without changing their passage order."""
    seen_questions: set[str] = set()
    for index, result in enumerate(results, start=1):
        if not isinstance(result, dict):
            raise ContractError(f"Ranked result record {index} must be an object.")
        question_id = result.get("question_id")
        if not isinstance(question_id, str) or not question_id.strip():
            raise ContractError(f"Ranked result record {index} has an empty or invalid question_id.")
        if question_id in seen_questions:
            raise ContractError(f"Duplicate question_id {question_id!r} in ranked results.")
        seen_questions.add(question_id)
        ranked_ids = result.get("passage_ids")
        if not isinstance(ranked_ids, list):
            raise ContractError(f"Ranked result {question_id!r} must contain a passage_ids list.")
        seen_passages: set[str] = set()
        for rank, passage_id in enumerate(ranked_ids, start=1):
            if not isinstance(passage_id, str) or passage_id not in passages_by_id:
                raise ContractError(
                    f"Ranked result {question_id!r} has unknown passage_id {passage_id!r} at rank {rank}."
                )
            if passage_id in seen_passages:
                raise ContractError(
                    f"Ranked result {question_id!r} repeats passage_id {passage_id!r} at rank {rank}."
                )
            seen_passages.add(passage_id)
    return results
