# Bob Customizations

A collection of custom skills and configurations for [IBM Bob](https://www.ibm.com/bob).

---

## Skills

### Estimate Cost

> Estimates the Bobcoin cost and token breakdown for a task **before any work begins**.

**Trigger:** `/estimate-cost <task description>`

**Usage**

```
/estimate-cost Write a GET /users API endpoint that returns all users from the database.
```

Bob will analyse the task complexity, measure your workspace, and return a structured cost report — including token breakdown, Bobcoin range, and cost-reduction tips — without starting the actual task.

Once you have your estimate, start a **new task** and paste your original prompt to begin the work.

**What the skill does**

1. Classifies task complexity (Tiny → XL) and estimates the number of tool turns.
2. Measures real workspace overhead and relevant file sizes using bundled Python scripts.
3. Calculates total input + output tokens across all turns.
4. Converts token totals to a Bobcoin range (±30% variance band).
5. Outputs a full cost report and stops — it does not begin the task.

**Files**

| File | Purpose |
|---|---|
| `SKILL.md` | Skill definition and prompt instructions |
| `scope-repo.py` | Derives an exploration multiplier from repo size |
| `count-overhead.py` | Measures fixed per-turn token overhead for this workspace |
| `measure-files.py` | Estimates token counts for a given list of files |
| `estimate-output.py` | Estimates Bob's output tokens per turn based on file contents |

