# RAG Under Pressure — Task 03: From PDFs to Knowledge

Implementation repository for [Task 03](https://github.com/opencodeiiita/RAGUnderPressure/issues/106)
of the **RAG Under Pressure** project (GeekHaven OpenCode, IIIT Allahabad).

This repository contains code to extract clean, traceable passages from the 32 NCERT Biology
PDFs (Classes 11 and 12). The baseline extractor produces one passage per physical page
with the official Page ID. This implementation improves the baseline by fixing **five
distinct text-quality problems** while preserving all source citations.

## Layout

```text
project/
├── scripts/
│   ├── extract_pages.py         # Baseline extractor (from starter pack)
│   ├── validate_retrieval.py    # Validator (from starter pack)
│   └── improve_passages.py      # Task 03: cleaning fixes for baseline passages
├── data/
│   ├── manifest.json            # Chapter list (public metadata)
│   └── pages.jsonl              # Page registry (public metadata)
├── src/
│   └── rag_under_pressure/
│       ├── extraction/
│       │   └── pdf.py           # Core extraction logic
│       ├── output.py            # Output path safety
│       └── retrieval/
│           └── schema.py        # Validation schema
└── NCERT_RAG_DATA/              # Your downloaded PDFs (NOT in Git)
    ├── Class_11/Biology/...
    └── Class_12/Biology/...
```

The two metadata files come from
[opencodeiiita/RAGUnderPressure `data/`](https://github.com/opencodeiiita/RAGUnderPressure/tree/main/data).
The PDFs come from the [project dataset on Google Drive](https://drive.google.com/drive/folders/1sBtIGsp5S-QEmpFrGldIeYEYgLQHDP06?usp=sharing)
— download and unpack the folder so that `NCERT_RAG_DATA/` sits next to
`scripts/`, `data/` and `src/`. Textbook PDFs are intentionally kept out of Git.

## The Five Problems Fixed

| # | Problem | Baseline Occurrences | Fix Description |
|---|---------|---------------------|-----------------|
| 1 | **Reprint footer** | 480 (every page) | Removes "Reprint 2026-27" line from end of every passage |
| 2 | **Running "BIOLOGY" header** | 225 | Removes standalone "BIOLOGY" lines that appear as running headers |
| 3 | **Printed page numbers** | 595 | Removes standalone page numbers (e.g., "88", "103") embedded in text |
| 4 | **Broken hyphenated words** | 119 | Joins words split across lines (e.g., "non-\nliving" → "nonliving") |
| 5 | **Repeated chapter titles** | 170 | Removes running chapter titles like "CELL: THE UNIT OF LIFE" |

All fixes preserve the official `source_page_ids`, `passage_id`, `document_id`,
and `physical_page_number` fields exactly as in the baseline. The passage count
remains 480.

## Setup

Python 3.12+ (developed on 3.12.10; works on any modern Python with a venv).

```sh
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 2. Install the only dependency (PyMuPDF)
pip install pymupdf
```

## Run

From the project root (the folder that contains `scripts/`, `data/`, `src/` and
`NCERT_RAG_DATA/`):

### 1. Baseline extraction (unchanged starter pack)
```sh
python scripts/extract_pages.py --output generated/task03-baseline.jsonl
python scripts/validate_retrieval.py --passages generated/task03-baseline.jsonl
```
Expected: **32 PDFs, 480 physical pages, 480 valid passages**.

### 2. Improved extraction (Task 03 deliverable)
```sh
python scripts/improve_passages.py \
    --input generated/task03-baseline.jsonl \
    --output generated/task03-improved.jsonl
python scripts/validate_retrieval.py --passages generated/task03-improved.jsonl
```
Expected: **480 valid improved passages** with ~1,589 fixes applied.

### 3. Quick test on one chapter
```sh
python scripts/extract_pages.py --document-id kebo108 --output generated/chapter-08-baseline.jsonl
python scripts/improve_passages.py \
    --input generated/chapter-08-baseline.jsonl \
    --output generated/chapter-08-improved.jsonl
```

## Before/After Examples

### Problem 1: Reprint footer (every page)
**Before (page 1):**
```
... Reductionist Biology ...
Reprint 2026-27
```
**After:** Footer removed, clean content ends at "Reductionist Biology".

### Problem 2: Running "BIOLOGY" header (225 pages)
**Before (page 4):**
```
88
BIOLOGY
Schwann (1839)...
```
**After:**
```
Schwann (1839)...
```

### Problem 3: Standalone printed page numbers (595 instances)
**Before (page 19):**
```
CELL: THE UNIT OF LIFE
103
EXERCISES
1. Which...
```
**After:**
```
EXERCISES
1. Which...
```

### Problem 4: Broken hyphenated words (119 instances)
**Before (page 2 of Chapter 2):**
```
... living or non-
living? ...
```
**After:**
```
... living or nonliving? ...
```

### Problem 5: Repeated chapter titles (170 instances)
**Before (page 19):**
```
CELL: THE UNIT OF LIFE
103
EXERCISES
```
**After:**
```
EXERCISES
```

## Validation

Both baseline and improved files pass the official validator:
```sh
python scripts/validate_retrieval.py --passages generated/task03-baseline.jsonl
# Valid passages: 480

python scripts/validate_retrieval.py --passages generated/task03-improved.jsonl
# Valid passages: 480
```

## What the Script Does Not Do

- No OCR (image-only pages yield no passage)
- No text extraction from figures/tables
- No chunking beyond page boundaries (each passage stays on one page)
- Search, ranking and Recall@K evaluation are for later tasks

## Dependencies

- `pymupdf` (PyMuPDF) — only runtime dependency
- Python standard library: `json`, `re`, `argparse`, `pathlib`, `dataclasses`, `hashlib`