#!/usr/bin/env python3
"""
measure-files.py
Usage: python3 measure-files.py <file1> [file2 ...]

Reads each file, counts lines and characters, and estimates tokens.
Prints a JSON array of { path, lines, chars, estimated_tokens }.

Token estimation: ~4 chars per token (GPT-family average).
Prints a final summary line: total_lines, total_chars, total_estimated_tokens.
"""
import json
import sys
from pathlib import Path

CHARS_PER_TOKEN = 4.0


def measure(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        return {"path": path, "error": "not found"}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        chars = len(text)
        tokens = round(chars / CHARS_PER_TOKEN)
        return {"path": path, "lines": lines, "chars": chars, "estimated_tokens": tokens}
    except Exception as e:
        return {"path": path, "error": str(e)}


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "No files provided. Usage: python3 measure-files.py <file1> [file2 ...]"}))
        sys.exit(1)

    results = [measure(f) for f in sys.argv[1:]]

    total_lines = sum(r.get("lines", 0) for r in results)
    total_chars = sum(r.get("chars", 0) for r in results)
    total_tokens = sum(r.get("estimated_tokens", 0) for r in results)

    output = {
        "files": results,
        "summary": {
            "file_count": len(results),
            "total_lines": total_lines,
            "total_chars": total_chars,
            "total_estimated_tokens": total_tokens,
        },
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
