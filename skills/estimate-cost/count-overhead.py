#!/usr/bin/env python3
"""
count-overhead.py
Measures the token contribution of files and config that Bob loads as fixed
overhead at task start, across four measurable categories:

  Rules       — AGENTS.md, .cursorrules, CLAUDE.md, etc.
  Skills      — SKILL.md files (workspace + global ~/.bob)
  MCP Tools   — estimated from enabled server entries in mcp.json
  Unmeasurable — System prompt + built-in tool definitions (fixed constant)

Usage:
    python3 .bob/skills/estimate-cost/count-overhead.py [--workspace-root PATH]

Output (JSON):
    {
      "rules_files":            [ { "path": "...", "tokens": N }, ... ],
      "skills_files":           [ { "path": "...", "tokens": N }, ... ],
      "mcp_servers":            [ { "name": "...", "enabled": true, "estimated_tokens": N }, ... ],
      "rules_tokens":           N,
      "skills_tokens":          N,
      "mcp_tokens":             N,
      "measured_tokens":        N,
      "unmeasurable_tokens":    N,
      "estimated_total_overhead": N,
      "note": "..."
    }
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

# Tokens Bob always pays for system prompt + built-in tool definitions.
# From Bob docs: baseline on a fresh task is ~8,500 total; Rules=~830,
# Skills=~454, meaning system+tools ≈ 7,216. Round to 7,200.
UNMEASURABLE_OVERHEAD = 7_200

CHARS_PER_TOKEN = 4.0

# Estimated tokens per enabled MCP server tool schema.
# Tool schemas are JSON objects with name, description, inputSchema — ~200 tokens each.
# Without querying the live server we can't know exact tool counts, so we use a
# conservative per-server estimate of 10 tools × 200 tokens = 2,000 tokens/server.
TOKENS_PER_MCP_SERVER = 2_000

# Glob patterns (relative to workspace root) for Rules category.
RULES_PATTERNS = [
    "AGENTS.md",
    ".bob/rules-*/AGENTS.md",
    "CLAUDE.md",
    ".cursorrules",
    ".roorules",
    ".github/copilot-instructions.md",
]

# Glob patterns for Skills category — workspace scope.
WORKSPACE_SKILLS_PATTERNS = [
    ".bob/skills/*/SKILL.md",
    ".agents/skills/*/SKILL.md",
    ".claude/skills/*/SKILL.md",
]

# Global skills root (~/.bob/skills/).
GLOBAL_SKILLS_PATTERN = "skills/*/SKILL.md"

# MCP config file locations to check (workspace first, then global).
MCP_CONFIG_PATHS = [
    ".bob/mcp.json",
    ".bob/mcp/config.json",
]
GLOBAL_MCP_CONFIG_PATHS = [
    ".bob/mcp.json",
    ".bob/mcp/config.json",
]

# Skills excluded from overhead (only active during estimation itself).
EXCLUDE_SKILL_NAMES = {"estimate-cost"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def measure_file(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        tokens = round(len(text) / CHARS_PER_TOKEN)
        return {"path": str(path), "tokens": tokens}
    except Exception as e:
        return {"path": str(path), "tokens": 0, "error": str(e)}


def collect(root: Path, patterns: list[str], exclude_skills: set[str] | None = None) -> list[dict]:
    seen: set[Path] = set()
    results: list[dict] = []
    for pattern in patterns:
        for p in sorted(root.glob(pattern)):
            if p.is_file() and p not in seen:
                if exclude_skills and p.parent.name in exclude_skills:
                    continue
                seen.add(p)
                results.append(measure_file(p))
    return results


def collect_global_skills(exclude_skills: set[str] | None = None) -> list[dict]:
    """Scan ~/.bob/skills/*/SKILL.md for globally installed skills."""
    global_root = Path.home() / ".bob"
    if not global_root.exists():
        return []
    seen: set[Path] = set()
    results: list[dict] = []
    for p in sorted(global_root.glob(GLOBAL_SKILLS_PATTERN)):
        if p.is_file() and p not in seen:
            if exclude_skills and p.parent.name in exclude_skills:
                continue
            seen.add(p)
            results.append(measure_file(p))
    return results


def parse_mcp_config(config_path: Path) -> list[dict]:
    """
    Parse an mcp.json and return one entry per enabled server with an
    estimated token cost for its tool schemas.
    """
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return []

    servers = data.get("mcpServers", {})
    results = []
    for name, cfg in servers.items():
        disabled = cfg.get("disabled", False)
        enabled = not disabled
        results.append({
            "name": name,
            "source": str(config_path),
            "enabled": enabled,
            "estimated_tokens": TOKENS_PER_MCP_SERVER if enabled else 0,
        })
    return results


def collect_mcp(workspace_root: Path) -> list[dict]:
    """Collect MCP server entries from workspace and global config files."""
    seen_names: set[str] = set()
    results: list[dict] = []

    # Workspace configs
    for rel in MCP_CONFIG_PATHS:
        path = workspace_root / rel
        if path.exists():
            for entry in parse_mcp_config(path):
                if entry["name"] not in seen_names:
                    seen_names.add(entry["name"])
                    results.append(entry)

    # Global configs
    global_bob = Path.home() / ".bob"
    for rel in GLOBAL_MCP_CONFIG_PATHS:
        path = global_bob / rel
        if path.exists():
            for entry in parse_mcp_config(path):
                if entry["name"] not in seen_names:
                    seen_names.add(entry["name"])
                    results.append(entry)

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Measure Bob fixed overhead (rules + skills + MCP)")
    parser.add_argument(
        "--workspace-root",
        default=".",
        help="Path to workspace root (default: current directory)",
    )
    args = parser.parse_args()

    root = Path(args.workspace_root).resolve()

    # Rules
    rules_files = collect(root, RULES_PATTERNS)
    rules_tokens = sum(f["tokens"] for f in rules_files)

    # Skills — workspace + global, deduplicated by skill name (workspace wins)
    workspace_skills = collect(root, WORKSPACE_SKILLS_PATTERNS, exclude_skills=EXCLUDE_SKILL_NAMES)
    workspace_skill_names = {Path(f["path"]).parent.name for f in workspace_skills}
    global_skills = [
        f for f in collect_global_skills(exclude_skills=EXCLUDE_SKILL_NAMES)
        if Path(f["path"]).parent.name not in workspace_skill_names
    ]
    skills_files = workspace_skills + global_skills
    skills_tokens = sum(f["tokens"] for f in skills_files)

    # MCP servers
    mcp_servers = collect_mcp(root)
    mcp_tokens = sum(s["estimated_tokens"] for s in mcp_servers)

    measured_tokens = rules_tokens + skills_tokens + mcp_tokens
    estimated_total = measured_tokens + UNMEASURABLE_OVERHEAD

    enabled_servers = [s["name"] for s in mcp_servers if s["enabled"]]
    disabled_servers = [s["name"] for s in mcp_servers if not s["enabled"]]

    output = {
        "rules_files": rules_files,
        "skills_files": skills_files,
        "mcp_servers": mcp_servers,
        "rules_tokens": rules_tokens,
        "skills_tokens": skills_tokens,
        "mcp_tokens": mcp_tokens,
        "measured_tokens": measured_tokens,
        "unmeasurable_tokens": UNMEASURABLE_OVERHEAD,
        "estimated_total_overhead": estimated_total,
        "note": (
            f"Rules ({rules_tokens}) + Skills ({skills_tokens}) measured from files. "
            f"MCP ({mcp_tokens}) estimated at {TOKENS_PER_MCP_SERVER} tokens per enabled server "
            f"({len(enabled_servers)} enabled: {enabled_servers or 'none'}; "
            f"{len(disabled_servers)} disabled: {disabled_servers or 'none'}). "
            f"System prompt + built-in tool definitions ({UNMEASURABLE_OVERHEAD}) are a fixed constant. "
            f"Total per-turn overhead estimate: {estimated_total} tokens."
        ),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
