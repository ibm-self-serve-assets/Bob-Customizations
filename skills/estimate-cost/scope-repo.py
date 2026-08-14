#!/usr/bin/env python3
"""
scope-repo.py
Analyses the workspace to produce a data-driven exploration multiplier that
refines the turn-count estimate beyond using just the profile midpoint.

The multiplier adjusts where within the complexity profile range Bob is
likely to land:
  - 1.0 = use the profile midpoint (default assumption)
  - > 1.0 = lean toward the high end of the range (more exploration needed)
  - < 1.0 = lean toward the low end (less exploration needed)

Signals used:
  - Total number of source files in the repo (proxy for how much Bob may need
    to grep/glob before finding the right files)
  - Directory depth (deeper trees require more navigation turns)
  - Presence of a test suite (adds verification turns)
  - Number of distinct top-level packages/modules (more modules = more
    cross-cutting impact to check)
  - Import density of key files matching the task keywords (how interconnected
    the code is — high coupling = more files to read)

Usage:
    python3 .bob/skills/estimate-cost/scope-repo.py [--task DESCRIPTION] [--root PATH]

Output (JSON):
    {
      "file_count": N,
      "tree_depth": N,
      "has_tests": true|false,
      "top_level_modules": N,
      "avg_imports_in_matching_files": N,
      "signals": { ... },
      "exploration_multiplier": 1.2,
      "adjusted_turns_note": "Use profile_midpoint × 1.2 as your turn estimate."
    }
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# File extensions considered source code (exclude assets, lock files, etc.)
SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".rb",
    ".cs", ".cpp", ".c", ".h", ".swift", ".kt", ".php", ".vue", ".svelte",
}

# Directories to ignore entirely
IGNORE_DIRS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__", ".mypy_cache",
    "dist", "build", ".next", ".nuxt", "coverage", ".pytest_cache",
    ".bob", ".agents", ".claude", ".cursor",
}

# Patterns that indicate a test suite exists
TEST_PATTERNS = [
    "**/test_*.py", "**/*_test.py", "**/*.test.js", "**/*.test.ts",
    "**/*.test.jsx", "**/*.test.tsx", "**/*.spec.js", "**/*.spec.ts",
    "**/tests/**/*.py", "**/__tests__/**",
]

IMPORT_RE = re.compile(
    r"^\s*(?:import|from|require|#include)\s+",
    re.MULTILINE,
)


def iter_source_files(root: Path) -> list[Path]:
    results = []
    for p in root.rglob("*"):
        if any(part in IGNORE_DIRS for part in p.parts):
            continue
        if p.is_file() and p.suffix in SOURCE_EXTENSIONS:
            results.append(p)
    return results


def tree_depth(root: Path) -> int:
    max_depth = 0
    for p in root.rglob("*"):
        if any(part in IGNORE_DIRS for part in p.parts):
            continue
        if p.is_file() and p.suffix in SOURCE_EXTENSIONS:
            depth = len(p.relative_to(root).parts)
            max_depth = max(max_depth, depth)
    return max_depth


def has_tests(root: Path) -> bool:
    for pattern in TEST_PATTERNS:
        matches = [
            p for p in root.glob(pattern)
            if not any(part in IGNORE_DIRS for part in p.parts)
        ]
        if matches:
            return True
    return False


def top_level_modules(root: Path) -> int:
    """Count distinct top-level source directories (or root-level source files)."""
    tops: set[str] = set()
    for p in root.iterdir():
        if p.name in IGNORE_DIRS:
            continue
        if p.is_dir() and any(
            f.suffix in SOURCE_EXTENSIONS for f in p.rglob("*") if f.is_file()
        ):
            tops.add(p.name)
        elif p.is_file() and p.suffix in SOURCE_EXTENSIONS:
            tops.add(p.name)
    return len(tops)


def avg_imports(files: list[Path]) -> float:
    if not files:
        return 0.0
    counts = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
            counts.append(len(IMPORT_RE.findall(text)))
        except Exception:
            pass
    return round(sum(counts) / len(counts), 1) if counts else 0.0


def files_matching_task(all_files: list[Path], task_keywords: list[str]) -> list[Path]:
    """Return files whose path contains any task keyword (case-insensitive)."""
    if not task_keywords:
        return all_files[:20]  # sample if no keywords
    matches = []
    for f in all_files:
        path_str = str(f).lower()
        if any(kw.lower() in path_str for kw in task_keywords):
            matches.append(f)
    return matches or all_files[:20]


def compute_multiplier(
    file_count: int,
    depth: int,
    tests: bool,
    modules: int,
    avg_imp: float,
) -> float:
    score = 1.0

    # File count signal
    if file_count > 200:
        score += 0.3
    elif file_count > 50:
        score += 0.15
    elif file_count < 10:
        score -= 0.15

    # Tree depth signal
    if depth > 6:
        score += 0.2
    elif depth > 3:
        score += 0.1
    elif depth <= 2:
        score -= 0.1

    # Test suite signal (adds verification turns)
    if tests:
        score += 0.15

    # Module spread signal
    if modules > 5:
        score += 0.15
    elif modules <= 2:
        score -= 0.1

    # Import density signal (high coupling = more files to chase)
    if avg_imp > 15:
        score += 0.1
    elif avg_imp < 3:
        score -= 0.1

    return round(max(0.5, min(score, 2.0)), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Scope repository for task exploration estimate")
    parser.add_argument("--task", default="", help="Task description (used to find relevant files)")
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    task_keywords = [w for w in re.split(r"\W+", args.task) if len(w) > 3]

    all_files = iter_source_files(root)
    file_count = len(all_files)
    depth = tree_depth(root)
    tests = has_tests(root)
    modules = top_level_modules(root)
    matching = files_matching_task(all_files, task_keywords)
    avg_imp = avg_imports(matching)

    multiplier = compute_multiplier(file_count, depth, tests, modules, avg_imp)

    output = {
        "file_count": file_count,
        "tree_depth": depth,
        "has_tests": tests,
        "top_level_modules": modules,
        "avg_imports_in_matching_files": avg_imp,
        "signals": {
            "large_repo": file_count > 50,
            "deep_tree": depth > 3,
            "test_suite_present": tests,
            "many_modules": modules > 5,
            "high_import_density": avg_imp > 15,
        },
        "exploration_multiplier": multiplier,
        "adjusted_turns_note": (
            f"Multiply the profile midpoint by {multiplier} to get adjusted turns. "
            f"Values >1.0 mean lean toward the high end of the complexity range; "
            f"<1.0 means lean toward the low end."
        ),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
