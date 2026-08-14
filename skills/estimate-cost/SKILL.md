---
name: estimate-cost
description: Use when the user types /estimate-cost followed by a task description — estimates the Bobcoin cost and token breakdown before execution.
metadata:
  disable-model-invocation: true
  argument-hint: "[describe your task here]"
---

# Estimate Cost

When the user runs `/estimate-cost <task description>`, produce a structured cost estimate **before any work begins**. Do not start the task itself.

## Step 1 — Parse the Task

Read the task description the user provided after `/estimate-cost`. If no description was given, ask:
> "Please describe the task you want to estimate (e.g. 'add a search feature', 'refactor the auth module', 'migrate the database schema')."

## Step 2 — Classify Task Complexity

Map the task to one of these profiles based on what it will require:

| Profile | Typical signals | Est. tool turns |
|---|---|---|
| **Tiny** | Single-file edit, no exploration needed | 2–4 |
| **Small** | 2–4 file edits, light exploration | 4–8 |
| **Medium** | Feature spanning 5–10 files, schema changes, frontend + backend | 8–18 |
| **Large** | New subsystem, multi-component changes, migrations, tests | 18–35 |
| **XL** | Architecture refactor, new service, extensive research | 35–60+ |

Then run the scope script to get a data-driven multiplier for the turn estimate:

```bash
python3 $(ls ~/.bob/skills/estimate-cost/scope-repo.py 2>/dev/null || ls .bob/skills/estimate-cost/scope-repo.py) --task "<task description>"
```

Read `exploration_multiplier` from the output. Apply it as:
```
turns = profile_midpoint × exploration_multiplier   (round to nearest integer)
```
If the script fails, use the profile midpoint as-is (multiplier = 1.0).

## Step 3 — Estimate Token Budget

### Measure workspace overhead

Run this first to get the actual fixed overhead for this workspace — it replaces the flat `~8,500` constant:

```bash
python3 $(ls ~/.bob/skills/estimate-cost/count-overhead.py 2>/dev/null || ls .bob/skills/estimate-cost/count-overhead.py)
```

Use `execute_command` to run it (try `python3` first, then `python` if not found). Read `estimated_total_overhead` from the JSON output as `fixed_per_turn`. If the script fails, fall back to `8,500`.

### Measure actual file sizes

Based on the task description, reason about which files Bob will likely need to read to complete the task. Use `glob` or `grep` if you need to locate files by name or content pattern.

Then run the bundled script with those file paths to get real token counts:

```bash
python3 $(ls ~/.bob/skills/estimate-cost/measure-files.py 2>/dev/null || ls .bob/skills/estimate-cost/measure-files.py) <file1> [file2 ...]
```

Use the `execute_command` tool to run it. Pass only the files genuinely relevant to the task — do not measure the whole repo. Parse the `summary.total_estimated_tokens` field from the JSON output as `file_reads`.

If the script cannot run (e.g. Python not available), fall back to `~500 tokens per file`.

### Calibrate output tokens per turn

Run the output estimator against the files most likely to be edited:

```bash
python3 $(ls ~/.bob/skills/estimate-cost/estimate-output.py 2>/dev/null || ls .bob/skills/estimate-cost/estimate-output.py) <file1> [file2 ...]
```

Read `suggested_output_per_turn` from the output and use it as `output_per_turn` below. If the script fails or finds no functions, use the default of `1,500`.

Use these remaining constants (cannot be measured from files):

- **Estimated input growth per turn** (messages accumulate): ~2,000 tokens/turn on average
- **Tool result overhead**: ~300 tokens per tool call result

Calculate:

```
turns           = profile_midpoint × exploration_multiplier  (from scope-repo.py, or midpoint)
fixed_per_turn  = estimated_total_overhead   (from count-overhead.py, or 8,500)
output_per_turn = suggested_output_per_turn  (from estimate-output.py, or 1,500)
input_growth    = turns × 2,000
file_reads      = summary.total_estimated_tokens  (from measure-files.py, or files × 500)
tool_results    = turns × 300

total_input_tokens  = (fixed_per_turn × turns) + input_growth + file_reads + tool_results
total_output_tokens = output_per_turn × turns

total_tokens = total_input_tokens + total_output_tokens
```

## Step 4 — Estimate Bobcoins

Use the rate **200,000 tokens = 1 Bobcoin**. Apply a ±30% range to account for variance in model verbosity and exploration depth:

```
bobcoins_mid = total_tokens / 200,000
bobcoins_low = bobcoins_mid × 0.7   (round to 2 decimal places)
bobcoins_high = bobcoins_mid × 1.3  (round to 2 decimal places)
```

Report as: **`bobcoins_low` – `bobcoins_high` Bobcoins**

## Step 5 — Output the Report

Format the response exactly like this:

---

## 💰 Cost Estimate: `<task summary>`

### Task Profile
- **Complexity**: `<profile name>` (~`<N>` turns estimated)
- **Files likely touched**: `<count>` (e.g. models.py, schemas.py, crud.py, App.jsx)

### Token Breakdown (per-turn × estimated turns)

| Category | Tokens |
|---|---|
| Fixed overhead (system + tools + rules + skills) | `<fixed_per_turn × turns>` |
| Messages growth (conversation accumulation) | `<input_growth>` |
| File reads (~`<N>` files) | `<file_reads>` |
| Tool result overhead | `<tool_results>` |
| **Total input tokens** | **`<total_input>`** |
| Output tokens (Bob's replies) | `<total_output>` |
| **Total tokens** | **`<total_tokens>`** |

### Bobcoin Estimate
> **`<bobcoins_low>` – `<bobcoins_high>` Bobcoins** (~$`<bobcoins_low × 0.50>` – $`<bobcoins_high × 0.50>` USD)

### Cost Drivers
List the top 2–3 things that will consume the most tokens for this specific task (e.g. "Reading large entry-point files", "Multi-file exploration to understand existing patterns", "Many short course-correction turns if the task is ambiguous").

### Tips to Reduce Cost
- Start a **fresh task** for this work (clears existing Messages overhead)
- Use `@filename` mentions only for the files Bob actually needs
- Break XL tasks into smaller sequential tasks

---

> ⚠️ **This is an estimate.** Actual Bobcoin consumption depends on model verbosity, how many files Bob needs to explore, and whether the task requires course-correction turns.

---

After delivering the report, **stop**. Do not begin the task unless the user explicitly asks you to proceed.
