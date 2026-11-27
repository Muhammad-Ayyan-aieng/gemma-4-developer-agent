# gemma-4-developer-agent

A software-engineering agent built on Gemma 4 for the `swegemma` competition.
Given a Python repository and an issue, the agent explores the code, reproduces
the bug, makes a minimal fix, verifies it, and submits a patch. The score is the
fraction of tasks whose hidden tests pass (resolution rate).

The agent is **declarative**: it is defined entirely in YAML and Markdown under
`submission/`, which the official harness compiles into a Google ADK agent.
No Python from this repository is executed by the harness.

> **Status:** baseline agent config, aligned with the official
> `sample_submission`.
>
> | Submission | Config | Public score |
> |---|---|---|
> | v1 baseline | 31B, 4 min / 40 tool calls per task, thinking 2048 | 0.08 |
> | v2 | thinking 512, prompt fixes (/tmp scripts, src layout, earlier edits, sync/async twins), helpers no longer end the turn | 0.12 |
> | v3 | v2 + edit_file fallback, at most 2 repro scripts before editing, never repeat a command | 0.10 |
> | v4 | v3 + 4.5 minutes per task | 0.10 |
> | v5 | 2 minutes and 20 tool calls per task, no helper agents | 0.05 |
> | v6 | organizers' sample_submission as their notebook submits it (12B, 1 min, 10 calls) | 0.00 |
> | v7 | exact resubmission of v4 (noise check) | 0.15 |
> | v8 | new base: prvsiyan's public "reproduce, then reject a failing patch" bundle (from Idris v24, Apache-2.0): one agent, 5 tools, 8 min, 34 calls, 60 s commands, temperature 1.0, thinking 4096, fix for broken edit_file strings; plus our sync/async-twin and src-layout rules | Notebook Timeout (no score) |
> | v9 | v8 with 5 minutes per task (prompt budget line changed to match) | 0.13 |
> | v10 | new base: Patchsmith V7 (public 0.22, Apache-2.0; 28 calls, temperature 0.2, strong stop-early rules) at 7 minutes, plus our issue checklist: sync/async twins, read the closest test, exact strings, edge cases (None/empty, defaults, sibling branches, rendered output), edit_file delimiter and recovery, submit once | not submitted (tested locally only) |
> | v11 | v10 + fixes for failures seen in the local v10 run: probes run as `timeout 20s python3 -` heredocs (no scratch files in the patch, no hanging probes), whole-function reads instead of tiny pages, submit after 5 minutes with an edit, best-guess fix instead of an empty patch (`baselines/v11_draft/`) | 0.15 |
> | v12 | v11 with thinking budget 2048 instead of 4096 (`baselines/v12_draft/`) | 0.17, repeat 0.17 |
> | v13 | v12 + "Know the repository" playbooks from real fix statistics (`data_maps/`), jump to definition with inspect.getsource, do not edit tests (`baselines/v13_draft/`); prompt 1,073 → 1,572 words | 0.10 |
> | v14 | v12 + one sentence: in rich the closest test file is tests/test_ plus the changed module name (45 of 48 practice tasks) (`baselines/v14_draft/`) | 0.17 |
> | v15 | v14 with 8 minutes per task; prompt time checkpoints moved to 5 and 6 minutes (`baselines/v15_draft/`) | 0.18 (finished within 12 h) |
> | v16 | v15 + the original issue pinned at the end of the prompt with the harness placeholder `{problem_description}`, so it survives history compaction (`baselines/v16_draft/`) | 0.17 |
> | v17 | v15 with 40 tool calls instead of 28, same 8 minutes (`baselines/v17_draft/`) | not yet submitted |
> | v18 | v17 + 30 s per command instead of 60 + the v16 issue pin: a deliberate combined step with few submissions left (`baselines/v18_draft/`) | Notebook Timeout (no score): with 40 calls, tasks that used to stop at 28 calls ran to 8 minutes |
> | v19 | v15 + one sentence: most FastAPI fixes land in four files, and documented examples may need the matching `docs_src` file (`baselines/v19_draft/`) | 0.15 |
> | v20 | v15 with 40 tool calls and 7 minutes (time checkpoints as v14); check its running time against v15 locally before submitting (`baselines/v20_draft/`) | local, 7 tasks: same resolved as v15 (1), 0.87x the time; extra calls went to paging through huge FastAPI files |
> | v21 | v15 with 30 s per command instead of 60: hung probes and test runs cost the full 60 s, and the agent often skips the prompt's `timeout 20s` (`baselines/v21_draft/`) | not yet submitted |
>
> Patchsmith's author reports very similar bundles scoring 0.17, 0.17, 0.13,
> 0.15, 0.12 and 0.22, so its true level is about 0.16. It is used because it
> finished within 12 hours at 8 minutes. v10 keeps a 1-minute margin for its
> extra rules.
>
> The 0.13 submission on Kaggle is labelled v9, so it was the v9 zip; v10 was
> never submitted, only tested locally (partial run, seed 2). v9 at 5 minutes
> finished within the 12-hour limit. v11 (v10 plus fixes from that local run)
> scored 0.15, level with the best v4 score; one score moves about ±0.05.
>
> v8 went over the 12-hour total: 8 minutes per task with thinking 4096 and the
> extra reproduce-and-check calls is too slow on the scorer. v4 at 4.5 minutes
> finished, so v9 uses 5.
>
> v8 switches base because that bundle's author measured it in paired local runs
> (20 of 30 audited tasks against 16 for Idris v24) and it shows about 0.18
> publicly. Our v4 is kept in `baselines/v4_ours/`, their exact files in
> `baselines/prvsiyan_retry2/`, and their notebook in `baselines/reference_notebooks/`.
>
> The identical v4 agent scored 0.10 and then 0.15, so one public score moves
> by about ±0.05 on its own. v2, v3 and v4 are therefore indistinguishable
> (best estimate for v4: about 0.125). A change only counts as better when it
> beats v4 by clearly more than 0.05, or wins on a larger local test.
>
> v5 rules out the idea that long per-task limits cost points by exhausting
> the 12-hour total: halving the time halved the score. About 4 minutes per
> task is the useful range for 31B; quality, not time, now limits the score.
>
> With roughly 100 hidden tasks and a score near 0.1, one submission has a
> standard error of about 0.03, so differences below ~0.05 between versions
> are within noise.
>
> Local runs (`notebooks/evaluate_agent.ipynb`, L4 x4, same 8 tasks, seed 0):
>
> | Version | Resolved | Wrong patch | No patch | Timed out |
> |---|---|---|---|---|
> | v1 | 3/8 | 2 | 3 | 5 |
> | v2 | 3/8 | 3 | 2 | 3 |
> | v4 + temperature 1.0 | 3/8 | 3 | 2 | 5 |
> | organizers' baseline (12B, 1 min, 10 calls) | 0/8 | 0 | 8 | 7 |
> | v4, new tasks (seed 1) | 2/8 | 4 | 2 | 4 |
>
> **Gradable on Kaggle** (`notebooks/check_gradable_tasks.ipynb`, official fix
> graded in Kaggle's Python 3.13 image): only 52 of 129 tasks. rich 39/48,
> FastAPI 10/67, requests 3/13, httpx 0/1. FastAPI is 52% of all tasks but its
> tests mostly fail to load here (newer Starlette, `on_startup`), and requests
> needs a working `httpbin`. Local runs from v8 on pick only gradable tasks, per
> repo in the full set's mix (16 tasks: 8 FastAPI, 6 rich, 2 requests). The
> results in the table above include ungradable tasks and undercount.
>
> The organizers' baseline never made an edit within 1 minute, so our design is
> clearly stronger. After v5, `submission/` was restored to the v4 state.
>
> Temperature 1.0 did not help: more timeouts despite 4.5 minutes, deeper
> wandering on hard tasks, and stray tokens in thoughts. We keep 0.2. The same
> three easy tasks are solved in every run, so this 8-task set no longer
> separates versions; later local tests should use other seeds.
>
> v2 cut timeouts but resolved the same 3 tasks. Its wrong patches: edited the
> sync package instead of the async twin (httpx_3672, now covered in the prompt),
> chose a different helper name than the hidden tests use (requests_7505), and
> missed a second bug in the same function (rich_3130).
>
> v3 with the 12B model (partial log, first 4 tasks) was worse than 31B: it
> looped (the same grep 18 times, then an empty patch on requests_7505),
> emitted tool calls as plain text, and needed all 40 calls where 31B used 29.
> We stay with 31B.

## Project layout

| Path | Purpose |
|------|---------|
| `submission/` | **Everything the harness receives.** Zipped as `submission.zip`. |
| `submission/agent.yaml` | The single agent: model, tools, prompt |
| `submission/eval_config.yaml` | Per-task budgets (time, tool calls, turns, command timeout) |
| `submission/prompts/system.md` | The agent's instructions |
| `submission/configs/sampling.yaml` | Sampling and thinking settings |
| `submission/LICENSE.txt`, `NOTICE.txt` | Apache-2.0 licence and the list of changes from the base bundle |
| `baselines/` | Earlier and reference agents (`v4_ours`, `prvsiyan_retry2`, `organizers_12b`), buildable with `--source` |
| `submission/skills/` | ADK skills (`SKILL.md`), not wired in yet |
| `scripts/build_submission.py` | Validates `submission/` and builds `dist/submission.zip` |
| `src/` | Our local tooling (evaluation, metrics, utils). Never submitted. |
| `experiments/` | Scripts to run evaluations, compare configs and analyse results |
| `notebooks/` | Kaggle setup and experiment notebooks |
| `tests/` | Unit tests for our local tooling |
| `results/` | Local evaluation outputs (git-ignored) |
| `adapters/` | LoRA adapters produced by fine-tuning (git-ignored) |

Only these file types are allowed inside `submission/`: `.yaml`, `.yml`, `.md`,
`.txt`, `.py`, `.json`, `.safetensors`.

## Building the submission

```bash
pip install -r requirements.txt
python scripts/build_submission.py
```

This checks `submission/` against the competition rules (file types, `!include`
paths, single model, tool names, generation limits) and writes
`dist/submission.zip` with `agent.yaml` at its root. Empty placeholder files are
left out. Upload the zip on the competition page.

## Testing on Kaggle

`notebooks/evaluate_agent.ipynb` runs our agent on a few practice tasks and
reports, per task, whether it was resolved, timed out or never submitted.

1. Build the zip: `python scripts/build_submission.py`.
2. On Kaggle, create a **private dataset** and upload `dist/submission.zip`.
   For later versions, use *New Version* on the same dataset.
3. Import `notebooks/evaluate_agent.ipynb` (File → Import Notebook), attach the
   competition, the `metric/gemma-4-developer-agent-wheelhouse` dataset, the
   Gemma 4 model variant and your dataset, pick a GPU, and *Run All*.
4. Change the **Settings** cell (model, thinking budget, time limit, …) to
   compare variants on the same tasks without editing `submission/`.

## Running locally

Requires the `swegemma` harness (not publicly installed on Kaggle), task data
and snapshots from the competition:

```bash
swegemma eval \
  --tasks tasks.jsonl \
  --snapshots-dir snapshots \
  --submission-dir submission \
  --results-dir results/run_01 \
  --task-ids <instance_id>
```

## Notes

- Model weights, datasets and generated results are not committed.
- Do not commit Kaggle credentials (`kaggle.json`) or `.env` files.
