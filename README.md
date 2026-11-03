# gemma-4-developer-agent

A software-engineering agent built on Gemma 4 that explores repositories, reproduces
bugs, proposes fixes, and verifies them against tests.

> **Status:** scaffolding only. Agent logic and competition integration are not
> implemented yet. They will be added after reviewing the official
> `HARNESS_README.md` and sample `agent.yaml`.

## Project layout

| Path | Purpose |
|------|---------|
| `agent.yaml` | Top-level agent definition (format pending the official harness spec) |
| `prompts/` | System and developer prompts |
| `configs/` | Model, sampling and evaluation settings |
| `sub_agents/` | Definitions for specialised sub-agents (code analysis, test analysis) |
| `skills/` | Skill guides (`SKILL.md`) for exploration, reproduction, fixing and verification |
| `src/agent/` | Agent runner and workflow orchestration |
| `src/evaluation/` | Evaluation harness and metrics |
| `src/utils/` | Logging and file helpers |
| `experiments/` | Scripts for evaluation runs, model comparison and result analysis |
| `notebooks/` | Kaggle setup and model experimentation notebooks |
| `tests/` | Unit tests |
| `results/` | Experiment outputs (git-ignored except `.gitkeep`) |
| `adapters/` | Fine-tuned adapter weights (git-ignored except `.gitkeep`) |

## Getting started

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` is intentionally empty until dependencies are chosen.

## Notes

- Model weights, datasets, and generated results are excluded from version control.
- Do not commit Kaggle credentials (`kaggle.json`) or `.env` files.
