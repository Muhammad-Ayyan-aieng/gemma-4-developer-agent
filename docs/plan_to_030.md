# Plan: from 0.15 to 0.30 by 2 December 2026

Written 2026-11-15. Today: v11 = 0.15 (best), v12 (thinking 2048) uploaded.
Deadline 2 December: 17 days, about 17 submissions, 2 final picks.

## 0. Honest maths first

- The public board has 58 tasks. 0.15 = about 9 solved. 0.30 = about 17 solved.
  We need **8 more tasks out of 58**. The best public score today is 0.29.
- One score moves about ±0.05 (3 tasks) by luck. So we only trust a change
  when the **local paired test** shows it, or a score jumps by more than 0.05.
- 0.30 is a stretch goal. A realistic goal is 0.20–0.25. The plan below
  chases the biggest levers first, so even a partial success moves us up.

## 1. Where the missing tasks are (from our v10 log, 11 tasks)

| What happened | Tasks | Issue code | Lever |
|---|---|---|---|
| Solved | 1 | — | — |
| Used all 28 calls on searching / tiny reads, no fix | 3 (rich_3063, rich_3942, rich_4076) | A-localize | **Faster localization** (section 2B, 2C) |
| Found the fix but timed out / long thinking | 2 (rich_4006, fastapi_14962) | A-time | thinking 2048 (v12), submit rule (v11) |
| Plausible fix, hidden tests failed | 1–5 (rich_3296 + FastAPI, FastAPI not trustworthy in that run) | B-quality | **Behaviour contract + regression run** (2D, 2E) |
| Scratch files in the patch, /tmp write failures | 2 + 7 wasted calls | A-tools | fixed in v11 |

So the biggest group is **localization**: the agent does not know the
repository and greps around until the budget runs out. Real engineers solve
this with knowledge of the codebase and "jump to definition". That is the
main idea of this plan.

## 2. How real engineers fix an issue, and how we put each step in the agent

What strong systems in research do (Agentless, SWE-agent, AutoCodeRover,
SpecRover, CORTEXA, Co-PatcheR) comes down to five steps: **understand →
localize → reproduce → repair → validate**. The best small-model systems win on
two things: better localization and checking the patch with tests.

### 2A. Understand: write the contract before touching code
Engineer: "What exactly must be true after my fix? What test would the
maintainer write?"
- The issue text is usually the **pull-request title and description** of the
  real fix (for example "Fix escaping trailing backslash"). The hidden tests
  are that PR's tests.
- Prompt feature: first thought must list (1) the public function/class
  involved, (2) one input and its exact expected output, (3) the test file the
  maintainer would add a test to.
- Already partly in the prompt ("Extract the behavior contract"). Make it
  concrete with the three items.

### 2B. Localize: jump to definition, do not grep around
Engineer: opens the definition from the public call, follows the call chain.
- Feature: **one command prints the exact function**:
  `python3 -c "import inspect, rich.markup as m; print(inspect.getsource(m.render))"`
  This replaces 3–6 calls of grep + small reads (rich_3063 spent 15 calls
  walking print → render_str → render_markup).
- Feature: follow the chain from the **public entry point in the issue**
  (Console.print, FastAPI app, requests.get) one level per call.
- Optional experiment: the harness also offers code-graph tools
  (search_similar_code, get_code_neighbors, get_code_subgraph). Patchsmith
  removed them. We can test adding get_code_neighbors (callers/callees) locally.
  Research suggests small agents use such tools only lexically, so this is a
  low-priority experiment.

### 2C. Know the codebase: repository playbooks (biggest new lever)
Engineer: a maintainer already knows where things live.
- Almost all tasks are from 3 repositories: FastAPI 52%, rich 37%,
  requests 10%. A short "map" of each one in the prompt saves many calls.
- Content per repository (about 120 words each):
  - main modules and what they own (for example rich: text.py = Text and
    spans, markup.py = [tags], segment.py = lines/cropping, cells.py = widths,
    console.py = print/render/export, table.py, panel.py, syntax.py,
    markdown.py, default_styles.py = style names)
  - where tests live and how they check (rich: render to a string and
    compare exact characters; FastAPI: TestClient + openapi JSON;
    requests: sessions/models/adapters tests)
  - how to render or call it in a probe (rich:
    Console(file=io.StringIO(), width=80, color_system=None)).
- **Engineering rule: no guessing paths.** We build the maps from the real
  task snapshots with a small Kaggle notebook (lists modules, classes and
  functions per repository). Then we write the playbook from that output.

### 2D. Reproduce, bounded
Engineer: smallest example that shows the bug, never hangs.
- Already in v11 (timeout 20s heredoc). Add: FastAPI apps in this
  environment can fail with `on_startup` TypeError (Starlette version). That
  is the environment, not the bug: then test the changed function directly.

### 2E. Validate like a maintainer
Engineer: runs the existing tests next to the change, not only the new case.
- Feature: after the fix, run **the existing test file of the changed module**
  with `timeout 60s python -m pytest -x -q tests/test_<module>.py` when pytest
  works. This catches broken behaviour (regressions), which a hidden test
  file also checks.
- Feature: if an existing test now fails **because the issue changes that
  behaviour**, that is expected (the hidden tests contain the new version);
  do not undo the fix, do not edit tests.

## 3. Tuning the model (what we can and cannot tune)

| Knob | Now | Test | How we decide |
|---|---|---|---|
| thinking_budget | 2048 (v12) | v11 (4096) vs v12 (2048), same 16 tasks | resolved count, timeouts |
| temperature | 0.2 | 0.0 vs 0.2 | tool-call errors, resolved |
| max_tool_calls | 28 | 32 only if local runs show average time per task well below 5 min | must keep 12 h total safe |
| max_time_minutes | 7 | keep | v8 timed out at 8 |
| code-graph tool | off | one tool on | calls to localize |

**Fine-tuning (LoRA)**: allowed by the rules, but not in this 2-week plan.
Reasons: the official model is a 4-bit QAT checkpoint, training a 31B LoRA
needs more GPU than Kaggle gives us, we would need hundreds of good agent
trajectories (we have about 10), and a broken adapter can cost a whole day.
Prompt + settings work gives more per day.

## 4. How we measure (the engineering loop)

1. Every local run: `ONLY_GRADABLE=True`, `STRATIFY=True`, 16 tasks,
   **same seed for both versions** (paired test), check_gradable_tasks output
   attached, Save & Run All.
2. The notebook settings can change thinking, temperature, time and calls
   **without a new zip**, so knob tests need no build.
3. After each run I label every failure (A/B codes) in a results table.
4. A change ships only if it solves more tasks on the same seed, or fixes a
   failure type without new ones.
5. Every version records its total run time, so we never hit the 12-hour
   limit again.

## 5. Calendar (one submission per day)

| Day | Submit | Local test (about 2 h each) | Build |
|---|---|---|---|
| 15 Nov | v12 (thinking 2048) | v11 vs v12, seed 2 | snapshot map notebook |
| 16 Nov | v11 repeat or v12 repeat (noise) | map notebook runs | v13 = playbooks (2C) + jump-to-definition (2B) |
| 17 Nov | v13 | v13, seed 2 | — |
| 18 Nov | best so far | v13, seed 3 (new tasks) | v14 = contract (2A) + validation (2E) |
| 19 Nov | v14 | v14, seed 2 and 3 | — |
| 20 Nov | best so far | temperature 0.0 test | v15 = knob winners |
| 21 Nov | v15 | graph-tool test | — |
| 22 Nov | **checkpoint**: keep what worked, drop what did not | 2 seeds of best | v16 |
| 23–28 Nov | v16–v20, one change each, from the most common failure in the latest log | 1 run per day | — |
| 29 Nov–1 Dec | repeats of the top 2 versions | — | — |
| 2 Dec | pick the 2 finals: highest **average** of repeats | — | — |

## 6. Risks and how we handle them

- **12-hour timeout** (lost v8): never raise time; raise calls only with
  local timing evidence.
- **Noise**: decide by paired local runs and repeats, not one score.
- **Kaggle GPU quota**: each run about 2 h; check the weekly quota on the
  Kaggle settings page before planning two runs a day.
- **Longer prompt slows the model**: keep the prompt under about 1,400 words;
  remove rules that the logs show are never needed.
