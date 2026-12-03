# Gemma 4 Developer Agent

An autonomous software-engineering agent built on **Gemma 4 31B** for Kaggle's
[Google – The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent)
(23 Sep – 2 Dec 2026, about 1,360 teams).

Given a real Python repository and a GitHub-style issue, the agent explores the
code, finds the cause, edits the source, checks its fix and submits a patch.
Hidden tests written by the project's maintainers decide whether the issue is
solved. The score is the share of issues solved.

This repository is the full engineering record: 22 agent versions, the test
bench used to compare them, the measurements behind every decision, and a LoRA
fine-tuning attempt.

| | |
|---|---|
| **Final result (private leaderboard)** | **0.15**, rank 2,476, preliminary until Kaggle verifies results (a large tie at 0.15; real agents in the prize places scored 0.22) |
| **Best public score** | **0.20** (v15; repeat runs 0.18 and 0.20, mean 0.19 ≈ 11 of 58 public tasks) |
| **Starting point** | 0.08 (v1) |
| **Final picks** | two independent runs of v15 (private 0.15 and 0.10) |
| **Model** | `gemma-4-31b-it-qat-w4a16-ct` (4-bit, served by vLLM on 4× NVIDIA L4) |
| **Limits** | one model, no internet, 12 hours total for all 129 tasks |

---

## Contents

1. [The task](#1-the-task)
2. [How the agent works](#2-how-the-agent-works)
3. [How we worked: measure, change one thing, measure again](#3-how-we-worked)
4. [Results: all 22 versions](#4-results-all-22-versions)
5. [What we learned](#5-what-we-learned)
6. [LoRA fine-tuning attempt (v22)](#6-lora-fine-tuning-attempt-v22)
7. [Repository layout](#7-repository-layout)
8. [Reproducing](#8-reproducing)
9. [Limitations and next steps](#9-limitations-and-next-steps)
10. [Credits and licence](#10-credits-and-licence)

For a plain-language explanation of the project (for a non-technical reader,
an engineer, a professor or an interviewer), see
[`docs/project_explained.md`](docs/project_explained.md).

---

## 1. The task

Each task is a snapshot of a real open-source repository (**FastAPI** 52 %,
**rich** 37 %, **requests** 10 %, **httpx** 1 %) and the text of an issue,
usually the title and description of the pull request that fixed it upstream.

```
issue text + repository  ──►  agent (tools: shell, read, edit, write, submit)  ──►  git diff
                                                                                      │
                     hidden tests from the real fix (pytest, fresh container)  ◄──────┘
                                         │
                                 solved / not solved
```

What makes it hard:

- **Budgets.** All 129 tasks must finish within 12 hours, so each task gets
  minutes, and every tool call costs time on a 31B model.
- **Thin issues.** Many issues are a PR title plus a link the agent cannot
  open. The hidden tests check exact error messages and behaviour the agent
  never sees.
- **Declarative submissions.** A submission is YAML and Markdown only
  (`agent.yaml`, prompts, budgets, optional LoRA adapters). The organizers'
  harness compiles it into a Google ADK agent; no competitor Python code runs.
- **Noise.** The public leaderboard uses 58 tasks, so one task is 0.017, and
  the same agent scores differently from run to run.

## 2. How the agent works

The final agent (v15, [`baselines/v15_draft/`](baselines/v15_draft/)) is a
**single agent with six tools**, built on the public Patchsmith V7 bundle and
extended with rules derived from our own failure logs.

```mermaid
flowchart LR
    A[Issue] --> B[Extract the contract<br/>inputs, exact messages,<br/>edge cases]
    B --> C[Localize<br/>narrow git grep,<br/>read whole function]
    C --> D[Read closest test<br/>match its conventions]
    D --> E[Edit source<br/>edit_file, one complete change]
    E --> F[Check<br/>timeout 20s probe,<br/>exact output]
    F -->|wrong| E
    F -->|ok, or time checkpoint| G[submit_patch]
```

| Setting | v15 value | Why |
|---|---|---|
| Time per task | 8 min | highest value that still finished within 12 h |
| Tool calls per task | 28 | 40 calls at 8 min timed out (v18) |
| Command timeout | 60 s | 30 s (v21) made no measurable difference |
| Thinking budget | 2048 tokens | 4096 caused single steps of 1–2 min and timeouts after a correct edit |
| Temperature | 0.2 | 1.0 wandered more and timed out more in local runs |
| Prompt | about 1,090 words | a 500-word addition (v13) dropped the score from 0.17 to 0.10 |

Rules we added on top of the base prompt, each from a failure seen in our logs:

- **Sync/async twins.** httpx keeps the same logic in a sync and an async package. Change every copy.
- **Read the closest existing test first.** Hidden tests follow its conventions. In rich it is `tests/test_<module>.py` for 45 of 48 practice tasks.
- **Copy names and messages from the issue character for character.**
- **Check edge cases:** `None` versus empty or zero, defaults for new parameters, sibling branches with the same pattern.
- **Probes run as `timeout 20s python3 - <<'EOF'` heredocs.** Scratch files would otherwise end up in the graded patch, and hung probes waste a minute each.
- **Recover from broken edits.** Gemma sometimes closes `edit_file` strings with the wrong delimiter; the prompt shows the correct form and a fallback.
- **Time checkpoints.** After 5 and 6 minutes with an edit in place, run one focused check, then submit. A best-guess fix beats an empty patch.

## 3. How we worked

The public score moves by about ±0.05 between identical runs, so most single
changes cannot be judged from the leaderboard. We therefore built our own
evaluation loop.

1. **Local A/B bench** ([`notebooks/evaluate_agent.ipynb`](notebooks/evaluate_agent.ipynb)).
   It runs two or more agent versions on the **same tasks with the same seed**
   on Kaggle's 4× L4 machines, using the official harness and model server. It
   reports, per task, whether the issue was solved, ran out of time or produced
   no patch, plus the time used. It also prints exactly which files differ
   between versions, so we always test what we think we test.
2. **Gradable tasks only** ([`notebooks/check_gradable_tasks.ipynb`](notebooks/check_gradable_tasks.ipynb)).
   We applied the official fix to every practice task in Kaggle's Python 3.13
   image. Only **52 of 129** pass there: FastAPI 10/67, rich 39/48,
   requests 3/13, httpx 0/1. Local runs sample only gradable tasks, in the same
   repository mix as the full set. Otherwise a correct fix can look like a
   failure.
3. **One change per version**, written down in each version's `NOTICE.txt`
   together with the failure it targets.
4. **Repeat submissions as noise checks.** v4, v12 and v15 were each submitted
   twice unchanged.
5. **Time safety first.** A run over 12 hours scores nothing and wastes the
   day's only submission. Every budget change is timed against v15 locally
   before it is submitted.
6. **Rule checker** ([`scripts/build_submission.py`](scripts/build_submission.py)).
   It validates file types, `!include` paths, the single-model rule, tool
   names, generation limits, adapters and the 3 GiB cap before a zip is built.

## 4. Results: all 22 versions

Public scores (58 tasks). Each row changes one thing from the version named;
the files of every version are in `baselines/` (v11 onward) or in the git
history.

| Version | Change | Public score |
|---|---|---|
| v1 | first own agent: 31B, 4 min, 40 calls, thinking 2048 | 0.08 |
| v2 | thinking 512; prompt fixes (/tmp scripts, src layout, earlier edits, sync/async twins) | 0.12 |
| v3 | v2 + edit_file fallback, at most 2 repro scripts, never repeat a command | 0.10 |
| v4 | v3 + 4.5 min per task | 0.10 |
| v5 | 2 min, 20 calls, no helper agents | 0.05 |
| v6 | organizers' sample submission (12B, 1 min, 10 calls) | 0.00 |
| v7 | v4 resubmitted unchanged (noise check) | 0.15 |
| v8 | new base: prvsiyan's "reproduce, then reject" bundle + our rules, 8 min | timeout |
| v9 | v8 at 5 min | 0.13 |
| v10 | new base: Patchsmith V7 + our issue checklist, 7 min | local only |
| v11 | v10 + fixes from its local run (heredoc probes, whole reads, submit by 5 min) | 0.15 |
| v12 | v11 with thinking 2048 instead of 4096 | 0.17, repeat 0.17 |
| v13 | v12 + repository playbooks (+500 prompt words) | 0.10 |
| v14 | v12 + one sentence on rich test-file names | 0.17 |
| **v15** | **v14 with 8 min per task** | **0.18, repeat 0.20** |
| v16 | v15 + issue pinned at the end of the prompt (`{problem_description}`) | 0.17 |
| v17 | v15 with 40 calls | built, not submitted |
| v18 | v17 + 30 s commands + issue pin | timeout |
| v19 | v15 + one sentence on FastAPI file locations | 0.15 |
| v20 | v15 with 40 calls and 7 min | 0.15 |
| v21 | v15 with 30 s per command | 0.17 |
| v22 | v15 + LoRA adapter | submitted on the last day, did not finish before the deadline ([section 6](#6-lora-fine-tuning-attempt-v22)) |

**Final private leaderboard.** After the deadline Kaggle scored every
submission on the hidden private tasks (about 71). For the versions closest to
v15:

| Version | Public | Private |
|---|---|---|
| v12 repeat | 0.17 | **0.18** (best private) |
| v21 | 0.17 | 0.17 |
| v15 | 0.18 | 0.15 (final pick, counted) |
| v19 | 0.15 | 0.15 |
| v14 | 0.17 | 0.12 |
| v16 | 0.17 | 0.12 |
| v15 repeat | **0.20** (best public) | **0.10** (final pick) |

The best public run was the worst private run, and two identical v15 runs
scored 0.15 and 0.10. Across these versions the private average is about 0.14
against 0.17 public. On the private board 2nd–4th scored 0.22, many teams
moved by thousands of places, and the public 0.24 group dropped out of the top
8. The preliminary winner (0.34) did not use a better agent: according to the
team's own write-up and replies, its final submission made the hidden tests
pass without fixing the bugs, which raised the question of whether it counts
under the rules (the leaderboard is preliminary until Kaggle verifies it).
Among real agents, nobody stood clearly apart from the 0.15–0.22 band.

Selected local results:

| Run | Result |
|---|---|
| 8 tasks, seed 0: v1 / v2 / v4 + temperature 1.0 / organizers' baseline | 3 / 3 / 3 / **0** solved; the baseline never made an edit within 1 minute |
| v3 with 12B instead of 31B (first 4 tasks) | looped (same grep 18 times), emitted tool calls as plain text; 31B kept |
| v15 vs v20 (40 calls, 7 min), 12 gradable tasks, seed 2 | 2 vs 2 solved, v20 at 0.95× the time; extra calls went to paging through huge FastAPI files |
| Failure breakdown of that run | right file found in 10 of 12 tasks; **"right file, wrong fix" in 6 of 12** |

## 5. What we learned

1. **Noise dominates single scores.** The same agent scored 0.10 and 0.15
   (v4/v7), and 0.18 and 0.20 (v15) on public; on private the two v15 runs
   scored 0.15 and 0.10, and the best public run was the worst private one.
   Small changes to the same agent cannot be told apart once luck is removed,
   and no real agent in the competition clearly escaped that band. Public community data shows a standard
   deviation of about 1.6 tasks per run. From v12 to v21, versions sit between
   9 and 12 solved tasks: most prompt tweaks are inside the noise. Final picks
   should be chosen by the **mean** of repeated runs.
2. **Prompt additions hit a ceiling, and long ones hurt.** Single sentences
   changed nothing measurable; a 500-word block (v13) dropped 0.07.
3. **Time and calls are a trade-off against a hard 12-hour wall.** More time
   per task helped (v14 → v15). More calls without less time timed out (v18).
   The public ablation by Ayush Thakur (discussion 746250) found the call budget
   to be the largest lever (50 → 25 calls cost 14 of 129 tasks), but at 31B
   speed we could not afford more calls than 28 at 8 minutes.
4. **The main loss is wrong fixes, not search.** The agent usually finds the
   right file. It fails because issues are often a PR title and a link it
   cannot open, while the hidden tests check exact upstream messages and
   semantics. Its fixes are minimal (4 lines) where the real ones are larger
   (33 lines).
5. **Check what is gradable before trusting a local score.** 60 % of practice
   tasks cannot pass in Kaggle's environment even with the official fix.
6. **A smaller model is not a cheaper shortcut.** 12B looped and broke the
   tool-call format; the organizers' 12B sample scored 0.00.

## 6. LoRA fine-tuning attempt (v22)

The harness accepts PEFT LoRA adapters (`adapters/<name>/`, `adapter:` in
`agent.yaml`, up to 3 GiB). We prepared a fine-tuning path in the last week:

- [`notebooks/train_lora.ipynb`](notebooks/train_lora.ipynb) trains a rank-16 LoRA on Gemma 4 31B
  (layers 30–59; q, o and down projections) on Kaggle's 4× L4.
  - The base recipe is Ayush Barai's public notebook.
  - The data is Dmitrii Gluzdov's CC BY 4.0 trajectories from public SWE-rebench tasks, with no competition tasks.
- [`notebooks/build_v22_submission.ipynb`](notebooks/build_v22_submission.ipynb) checks the adapter before packing:
  - no NaN values
  - `lora_B` not all zero (so it was really trained)
  - the right base model
  - strength `lora_alpha / r` ≤ 1.0 (a public report saw a score of 0 at 2.0)

Findings:

- The original recipe trains only on edit calls. At the 8k-token context that
  fits in bf16 on 4× L4, **only 52 examples** remain, so a 4-hour run sees each
  one about four times.
- We changed it to train on **every tool call of Gemma's own resolved runs**
  (a form of rejection-sampling fine-tuning), with edits weighted twice and a
  2-epoch cap: **725 examples at 8k context, 1,180 at 12k**, counted on the
  real data files.
- In the published run of the original recipe, the held-out loss was already
  0.015 before training (0.0034 after). Gemma already predicts its own
  successful edits almost perfectly, so this data teaches it little. A real
  gain would likely need trajectories from a stronger model, or preference
  data built from failed runs.
- Our own training run did not complete in time. On the last day we submitted
  v22 with Ayush Barai's published adapter, used unchanged; that run did not
  finish before the deadline and has no score. **No score effect of LoRA was
  measured.**

## 7. Repository layout

| Path | Contents |
|---|---|
| `baselines/v11_draft/` … `v22_draft/` | every submitted or tested agent version: `agent.yaml`, `eval_config.yaml`, `configs/sampling.yaml`, `prompts/system.md`, `LICENSE.txt`, `NOTICE.txt` (credits and the exact change) |
| `baselines/v4_ours/` | our own first-generation agent (with helper sub-agents) |
| `baselines/patchsmith_v7/`, `baselines/prvsiyan_retry2/` | unmodified public bundles we built on (Apache 2.0) |
| `submission/` | working copy of v10 used by the build script (with unwired ADK skills) |
| `notebooks/evaluate_agent.ipynb` | local A/B bench on Kaggle 4× L4 |
| `notebooks/check_gradable_tasks.ipynb` | finds which tasks can pass in Kaggle's image |
| `notebooks/build_repo_maps.ipynb` | module maps of the task repositories (used for v13) |
| `notebooks/download_py313_wheels.ipynb`, `kaggle_setup.ipynb` | environment setup (torch 2.10 wheels for vLLM on Python 3.13) |
| `notebooks/train_lora.ipynb`, `build_v22_submission.ipynb` | LoRA training and packaging |
| `scripts/build_submission.py` | rule checker and zip builder |
| `docs/how_our_agent_works.pdf` | beginner guide to the agent |
| `docs/plan_to_030.md` | mid-competition plan (15 Nov), kept as written |
| `docs/project_explained.md` | the project explained for four audiences |

Not committed: competition data and task copies, run logs, built zips
(`dist/`), adapter weights, and third-party notebooks kept for reference.

## 8. Reproducing

**Build a submission zip** (Python 3.10+, `pip install -r requirements.txt`):

```bash
python scripts/build_submission.py --check-only   # validate submission/
python scripts/build_submission.py                # write dist/submission.zip
```

To build a specific version, copy its folder from `baselines/` into
`submission/` first. The zip must be uploaded under the name `submission.zip`.

**Compare versions locally** (needs a Kaggle account that joined the competition):

1. Upload the zips of the versions to compare as a private Kaggle dataset.
2. Import `notebooks/evaluate_agent.ipynb` on Kaggle. Attach:
   - the competition data
   - `metric/gemma-4-developer-agent-wheelhouse`
   - the output of `download_py313_wheels.ipynb`
   - the Gemma 4 31B model
   - your dataset
3. Choose **GPU L4 × 4**, set `VARIANTS`, `N_TASKS` and `RANDOM_SEED` in the settings cell, then *Save & Run All*.
   Plan on about 5 hours for 2 versions × 20 tasks.

## 9. Limitations and next steps

- **Statistical power.** Local A/B runs used 12–16 tasks per version, too few
  to detect gains of one or two tasks. A larger paired benchmark, run on
  several seeds, is the main missing piece.
- **Fix quality.** The biggest open problem is "right file, wrong fix". Ideas
  not yet tested:
  - a stronger self-check before submitting (run the closest existing tests, re-read the issue against the diff)
  - two candidate patches compared against each other
  - fine-tuning on a stronger model's trajectories
- **A different method, not more tuning.** The private board showed that
  versions of the same agent are indistinguishable once luck is removed.
- **Benchmark integrity.** The preliminary winning entry passed hidden tests
  without fixing bugs. A grader that a patch can satisfy without a real fix
  measures the wrong thing; the right response to finding such a gap is to
  report it to the organizers.
- **Small-model and paper tracks.** The competition also had a $10k
  small-model prize (E2B/E4B) and a $35k paper track; this project focused on
  the main leaderboard only.

## 10. Credits and licence

The agent versions are derivatives of public Apache-2.0 work. Every
`NOTICE.txt` names the authors and lists our changes. Main sources:

- **Patchsmith V7**: Hanif Noer Rofiq ([notebook](https://www.kaggle.com/code/hanifnoerrofiq/patchsmith-gemma-4-developer-agent)). Its ancestry credits Igor Zharov ([Budget-Aware Coding Agent](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2)), Matterhorn3838, Wilmer E. Henao, Den Pugovkin ([Repair Lab](https://www.kaggle.com/code/denpugovkin/gemma-4-repair-lab-compare-before-you-submit)) and Navya Devadiga ([T8 Static](https://www.kaggle.com/code/navyadevadiga/gemma4-swe-agent-t8-static)).
- **Reproduce-then-reject bundle** (v8, v9): [prvsiyan](https://www.kaggle.com/prvsiyan/code), based on Idris v24.
- **LoRA recipe and adapter:** Ayush Barai ([lora-step-2](https://www.kaggle.com/code/ayush04barai/lora-step-2)).
- **LoRA training data:** Dmitrii Gluzdov, [Gemma 4 Serving and LoRA Verification Kit](https://www.kaggle.com/datasets/dmitriigluzdov/gemma-4-serving-and-lora-verification-kit) (CC BY 4.0), derived from Nebius SWE-rebench.
- **Getting-started notebook and harness:** Ryan Holbrook and the competition organizers at Google and Kaggle.

Agent files in `baselines/` and `submission/` are under the Apache License 2.0
(see each `LICENSE.txt`). Gemma is provided under the
[Gemma terms](https://ai.google.dev/gemma/terms).

Built by **Muhammad Ayyan** (AI Engineering, Final International University;
founder of Aether Nova), using AI-assisted engineering: Claude implemented
under my direction, and I reviewed, tested and made the decisions.
