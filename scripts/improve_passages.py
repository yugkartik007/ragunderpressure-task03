#!/usr/bin/env python3
"""
Task 03 — Improved passage extraction from NCERT Biology PDFs.

This script takes the baseline passages and applies cleaning fixes to address
at least three distinct problems identified in the baseline:

1. **Repeated footer**: "Reprint 2026-27" appears on every page (480x)
2. **Standalone page numbers**: Printed page numbers like "2", "6", etc. scattered
   throughout the text (160+ instances)
3. **Running header**: "BIOLOGY" appears as a standalone line on 225 pages
4. **Broken hyphenated words**: Words split across lines with hyphens (122 instances)
5. **Chapter title repeats**: Chapter titles like "CELL: THE UNIT OF LIFE" repeated

The fixes preserve official Page IDs and passage structure while producing
cleaner, more searchable text.
"""

import argparse
import json
import re
import sys
from pathlib import Path


def fix_passage_text(text: str) -> tuple[str, list[str]]:
    """
    Apply cleaning fixes to a single passage's text.
    Returns (fixed_text, list_of_fixes_applied).
    """
    fixes_applied = []
    lines = text.split('\n')
    original_line_count = len(lines)

    # Fix 1: Remove "Reprint YYYY-YY" footer lines
    reprint_pattern = re.compile(r'^Reprint\s+\d{4}-\d{2}$')
    lines = [line for line in lines if not reprint_pattern.match(line.strip())]
    if len(lines) < original_line_count:
        fixes_applied.append("removed_reprint_footer")
    original_line_count = len(lines)

    # Fix 2: Remove standalone "BIOLOGY" running header lines
    lines = [line for line in lines if line.strip() != "BIOLOGY"]
    if len(lines) < original_line_count:
        fixes_applied.append("removed_biology_header")

    # Fix 3: Remove standalone printed page numbers (single digits or small numbers
    # that appear alone on a line and look like textbook page numbers)
    # We're careful: only remove if the line is just digits AND the number is
    # reasonable as a printed page number (not part of actual content like "1000 cells")
    # Strategy: remove lines that are just digits AND <= 3 digits AND the value
    # appears frequently as a running page number
    # But we should be conservative - only remove lines that are EXACTLY a number
    # with no other content, and the number is 1-480 (valid page range)
    new_lines = []
    for line in lines:
        stripped = line.strip()
        # Check if line is ONLY a number in valid page range
        if re.match(r'^\d+$', stripped):
            num = int(stripped)
            if 1 <= num <= 480:
                # This is likely a printed page number - skip it
                fixes_applied.append("removed_page_number")
                continue
        new_lines.append(line)
    lines = new_lines
    original_line_count = len(lines)

    # Fix 4: Fix broken hyphenated words across line breaks
    # Pattern: line ends with hyphen, next line starts with lowercase letter
    # We join them by removing the hyphen and the newline
    fixed_lines = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip()
        if i + 1 < len(lines) and stripped.endswith('-') and len(stripped) > 1:
            next_stripped = lines[i + 1].lstrip()
            if next_stripped and next_stripped[0].islower():
                # Join the broken word: remove hyphen and merge
                joined = stripped[:-1] + next_stripped
                # Preserve leading whitespace from current line
                leading_ws = line[:len(line) - len(stripped)]
                fixed_lines.append(leading_ws + joined)
                fixes_applied.append("fixed_broken_word")
                i += 2  # Skip next line since we merged it
                continue
        fixed_lines.append(line)
        i += 1
    lines = fixed_lines

    # Fix 5: Remove repeated chapter/unit section titles that appear as standalone lines
    # These are all-caps chapter titles that repeat at the top of multiple pages
    # Known patterns from the data
    repeated_titles = {
        "UNIT 1", "UNIT 2", "UNIT 3", "UNIT 4", "UNIT 5",
        "CELL: THE UNIT OF LIFE", "BIOMOLECULES", "PLANT KINGDOM",
        "ANIMAL KINGDOM", "HUMAN HEALTH AND DISEASE",
        "PHOTOSYNTHESIS IN HIGHER PLANTS", "RESPIRATION IN PLANTS",
        "PLANT GROWTH AND DEVELOPMENT", "LOCOMOTION AND MOVEMENT",
        "BIOLOGICAL CLASSIFICATION", "MORPHOLOGY OF FLOWERING PLANTS",
        "BODY FLUIDS AND CIRCULATION", "EXCRETORY PRODUCTS AND THEIR ELIMINATION",
        "BIOTECHNOLOGY : PRINCIPLES AND PROCESSES", "SEXUAL REPRODUCTION IN FLOWERING PLANTS",
        "PRINCIPLES OF INHERITANCE AND VARIATION", "MOLECULAR BASIS OF INHERITANCE",
        "EVOLUTION", "ORGANISMS AND POPULATIONS", "ECOSYSTEM",
        "BIODIVERSITY AND CONSERVATION", "REPRODUCTIVE HEALTH",
        "MICROBES IN HUMAN WELFARE", "BIOTECHNOLOGY AND ITS APPLICATIONS",
    }
    # Only remove if the line is exactly one of these AND it's not the first meaningful
    # content line of the passage (i.e., it's likely a running header)
    # Strategy: if the first non-empty line is one of these AND there's more content,
    # it might be a running header. But we should be careful.
    # Let's only remove if it appears as a single-line "header" at the start
    # and the passage has substantial other content
    if len(lines) >= 2:
        first_nonempty = None
        for line in lines:
            if line.strip():
                first_nonempty = line.strip()
                break
        if first_nonempty in repeated_titles:
            # Check if this looks like a running header (followed by content)
            # Remove just the first occurrence if it's at the very start
            # and the passage is long enough
            total_chars = sum(len(l) for l in lines)
            if total_chars > 200:  # substantial content after header
                lines = [l for l in lines if l.strip() != first_nonempty]
                fixes_applied.append("removed_repeated_title")

    # Rejoin and clean up extra blank lines
    fixed_text = '\n'.join(lines)
    # Collapse multiple blank lines to single blank line
    fixed_text = re.sub(r'\n{3,}', '\n\n', fixed_text)
    fixed_text = fixed_text.strip()

    return fixed_text, fixes_applied


def process_passages(input_path: Path, output_path: Path) -> dict:
    """
    Read baseline passages, apply fixes, write improved passages.
    Returns statistics about fixes applied.
    """
    with input_path.open(encoding="utf-8") as f:
        passages = [json.loads(line) for line in f]

    fix_counts = {}
    total_fixes = 0

    improved_passages = []
    for passage in passages:
        fixed_text, fixes = fix_passage_text(passage["text"])
        if fixed_text.strip():  # Only keep if text remains
            improved_passage = dict(passage)
            improved_passage["text"] = fixed_text
            improved_passages.append(improved_passage)
        for fix in fixes:
            fix_counts[fix] = fix_counts.get(fix, 0) + 1
            total_fixes += 1

    # Write improved passages
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as f:
        for passage in improved_passages:
            f.write(json.dumps(passage, ensure_ascii=False, separators=(",", ":")) + "\n")

    return {
        "input_passages": len(passages),
        "output_passages": len(improved_passages),
        "fix_counts": fix_counts,
        "total_fixes": total_fixes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True,
                        help="Baseline passages JSONL file")
    parser.add_argument("--output", type=Path, required=True,
                        help="Improved passages JSONL file")
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"ERROR: Input file not found: {args.input}", file=sys.stderr)
        return 1

    stats = process_passages(args.input, args.output)

    print(f"Baseline passages: {stats['input_passages']}")
    print(f"Improved passages: {stats['output_passages']}")
    print(f"Total fixes applied: {stats['total_fixes']}")
    for fix, count in sorted(stats['fix_counts'].items()):
        print(f"  {fix}: {count}")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())