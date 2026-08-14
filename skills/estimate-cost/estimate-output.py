#!/usr/bin/env python3
"""
estimate-output.py
Samples source files to calibrate the output token estimate per turn.

Bob's output per turn depends on how large the edits it makes tend to be,
which correlates with the average function/method size in the codebase.
Projects with long, dense functions produce larger diffs per turn; projects
with short utility functions produce smaller ones.

This script computes the average function length across the supplied files
and returns a suggested `output_per_turn` value to use in the cost formula
instead of the flat 1,500-token default.

Usage:
    python3 .bob/skills/estimate-cost/estimate-output.py <file1> [file2 ...]

Output (JSON):
    {
      "files_analysed": N,
      "total_functions_found": N,
      "avg_function_lines": N,
      "output_token_multiplier": 1.2,
      "suggested_output_per_turn": 1800,
      "note": "..."
    }
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# Default output tokens per turn (Bob docs baseline)
BASE_OUTPUT_PER_TURN = 1_500

# Regex patterns to detect function/method definitions per language
FUNC_PATTERNS: list[re.Pattern] = [
    re.compile(r"^(?:async\s+)?def\s+\w+", re.MULTILINE),           # Python
    re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+\w+", re.MULTILINE),  # JS/TS
    re.compile(r"^\s*(?:public|private|protected|static|async)?\s*\w+\s*\(", re.MULTILINE),  # Java/C#
    re.compile(r"^(?:pub\s+)?fn\s+\w+", re.MULTILINE),              # Rust
    re.compile(r"^func\s+\w+", re.MULTILINE),                        # Go
]

# Detects start of any function block (used to split file into chunks)
SPLIT_PATTERN = re.compile(
    r"^(?:(?:async\s+)?def\s|(?:export\s+)?(?:async\s+)?function\s|(?:pub\s+)?fn\s|func\s)",
    re.MULTILINE,
)


def count_functions(text: str) -> int:
    total = 0
    for pat in FUNC_PATTERNS:
        total += len(pat.findall(text))
    # Avoid double-counting: return max match across patterns
    return max(len(pat.findall(text)) for pat in FUNC_PATTERNS) if total else 0


def avg_function_lines(text: str) -> float:
    """Split file at function boundaries and return average chunk line count."""
    chunks = SPLIT_PATTERN.split(text)
    # First chunk is module-level code before any function — skip if short
    chunks = [c for c in chunks if c.strip()]
    if not chunks:
        return 0.0
    line_counts = [c.count("\n") + 1 for c in chunks]
    return round(sum(line_counts) / len(line_counts), 1)


def analyse_file(path: Path) -> dict | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        fn_count = count_functions(text)
        avg_lines = avg_function_lines(text)
        return {
            "path": str(path),
            "function_count": fn_count,
            "avg_function_lines": avg_lines,
        }
    except Exception as e:
        return {"path": str(path), "error": str(e)}


def compute_multiplier(avg_lines: float) -> float:
    """
    Map average function length to an output token multiplier.
    Calibrated against the BASE_OUTPUT_PER_TURN of 1,500:
      - Short functions  (<10 lines)  → smaller edits → 0.8×
      - Average          (10–30 lines) → baseline      → 1.0×
      - Long functions   (30–60 lines) → larger edits  → 1.3×
      - Very long        (>60 lines)   → much larger   → 1.6×
    """
    if avg_lines < 10:
        return 0.8
    elif avg_lines < 30:
        return 1.0
    elif avg_lines < 60:
        return 1.3
    else:
        return 1.6


def main() -> None:
    if len(sys.argv) < 2:
        print(json.dumps({"error": "No files provided. Usage: python3 estimate-output.py <file1> [file2 ...]"}))
        sys.exit(1)

    results = [r for path in sys.argv[1:] if (r := analyse_file(Path(path))) is not None]
    valid = [r for r in results if "error" not in r and r.get("avg_function_lines", 0) > 0]

    if not valid:
        fallback = {
            "files_analysed": len(results),
            "total_functions_found": 0,
            "avg_function_lines": 0,
            "output_token_multiplier": 1.0,
            "suggested_output_per_turn": BASE_OUTPUT_PER_TURN,
            "note": "No functions detected — using baseline output_per_turn of 1,500.",
        }
        print(json.dumps(fallback, indent=2))
        return

    total_fns = sum(r.get("function_count", 0) for r in valid)
    overall_avg = round(sum(r["avg_function_lines"] for r in valid) / len(valid), 1)
    multiplier = compute_multiplier(overall_avg)
    suggested = round(BASE_OUTPUT_PER_TURN * multiplier)

    output = {
        "files_analysed": len(valid),
        "total_functions_found": total_fns,
        "avg_function_lines": overall_avg,
        "output_token_multiplier": multiplier,
        "suggested_output_per_turn": suggested,
        "note": (
            f"Average function length across sampled files: {overall_avg} lines. "
            f"Multiplier {multiplier}× applied to base {BASE_OUTPUT_PER_TURN} tokens/turn → "
            f"use {suggested} as output_per_turn in the cost formula."
        ),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
