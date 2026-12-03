# The project explained for four audiences

The same project, told four ways: to a non-technical person, to an engineer, to
a professor and to an interviewer. Each version is short enough to say out
loud. The facts are the same in all four. Only the depth and the vocabulary
change.

**Key numbers to remember**

| | |
|---|---|
| Competition | Google – The Gemma 4 Developer Agent Competition (Kaggle), Sep–Dec 2026, about 1,360 teams |
| Task | fix real bugs in real Python projects (FastAPI, rich, requests) automatically |
| Model | Google's open model Gemma 4, 31 billion parameters, 4-bit, on 4 GPUs |
| Result | 0.08 → **0.20** public score; best agent averages **0.19** (about 11 of 58 tasks) |
| Final (private) | **0.15**, rank 2,476 in a large tie (preliminary); real agents in the prize places scored 0.22; the 0.34 winner gamed the tests; no prize |
| Versions | 22, each changing one thing |
| Main finding | the same agent scores ±0.05 differently from run to run, so most "improvements" are noise unless measured carefully |

---

## 1. For a non-technical person (about 1 minute)

> Google ran a worldwide competition: build an **AI assistant that fixes bugs
> in software by itself**. You give it a real project and a complaint like
> "this button shows the wrong error message". It has to read the code, find
> the problem, change the code and hand in the fix. Then hidden checks, written
> by the people who maintain that software, decide whether the fix is right.
>
> The hard part: the AI has only a few minutes per bug, it runs on a free open
> model rather than a giant paid one, and the bug descriptions are often just
> one line.
>
> I built 22 versions of this assistant over ten weeks. My best version fixes
> about one bug in five on its own, more than double what my first version
> did. More than 1,300 teams took part.
>
> The most interesting lesson was about **luck**. If you submit exactly the
> same assistant twice, it gets different scores. So I learned to test every
> idea several times, like a scientist, instead of trusting one lucky number.

**Analogy that works well:** it's like training a junior mechanic who gets 8
minutes per car and a one-line note from the customer. You can't make them
smarter overnight, but you can teach them good habits: read the manual for
that exact part first, test the car after the repair, don't leave tools
inside the engine.

---

## 2. For an engineer (about 2–3 minutes)

> It's a SWE-bench-style setup. Each task is a repository snapshot plus an
> issue (usually the upstream PR title and description). The agent works in a
> Docker sandbox with six tools: shell, read_file, edit_file, write_file,
> get_status and submit_patch. Its `git diff` is applied in a fresh container,
> and the upstream PR's tests decide pass or fail. The model is fixed: Gemma 4
> 31B, 4-bit QAT, served by vLLM on 4× L4. All 129 tasks share a 12-hour
> budget.
>
> Submissions are declarative: `agent.yaml`, a system prompt, sampling and
> budget YAML, optional LoRA adapters. The harness compiles them into a Google
> ADK agent, so all the engineering is in the agent's policy (prompt), its
> budgets and the evaluation loop.
>
> The final agent is a single ReAct-style agent. It extracts a behaviour
> contract from the issue, localizes with narrow `git grep` and whole-function
> reads, reads the closest existing test to copy its conventions, makes one
> complete `edit_file` change, checks it with a time-boxed heredoc probe and
> submits. Every rule I added came from a failure in my logs:
>
> - sync/async twin modules in httpx
> - scratch files polluting the graded diff
> - hung probes eating 60 s each
> - Gemma's broken `edit_file` delimiters
> - thinking steps of 1–2 minutes causing timeouts
>
> The most useful engineering was the **evaluation infrastructure**:
>
> - **A/B bench.** A Kaggle notebook runs N agent versions on the same seeded
>   task sample with the official harness, and diffs the agent files.
> - **Gradable-task filter.** Only 52 of 129 practice tasks pass in Kaggle's
>   Python 3.13 image even with the official fix, mostly because of FastAPI and
>   Starlette version drift. Without the filter, correct fixes look like
>   failures.
> - **A rule checker** for the submission zip.
>
> Results:
>
> - Public score went from 0.08 to 0.20.
> - Repeat runs of one config vary by about ±0.05, and most prompt tweaks are
>   inside that noise.
> - Budget changes matter most, but every one has to be timed against the
>   12-hour wall: two of my versions timed out and scored nothing.
> - The remaining failure mode is "right file, wrong fix" (6 of 12 in my last
>   local run). The agent finds the code but can't infer the exact upstream
>   semantics from a one-line issue.
>
> I also prepared a LoRA path. The public recipe only kept 52 training
> examples, so I rewrote the data selection to use every tool call from
> resolved trajectories: 725 examples at 8k context. It didn't finish
> training before the deadline, so I have no score for it.

**Likely follow-up questions**

- *Why not a multi-agent setup?* I tried helper sub-agents early (v4). On a
  31B model each extra turn costs time, and the best public results were all
  single agents. Under a hard time budget, simpler won.
- *Why not the code-graph tools?* They need exact fully qualified symbol ids
  and usually returned nothing. `git grep` was faster and reliable.
- *What would you do with more time?* A larger paired benchmark over several
  seeds, a self-check that runs the closest existing tests before submitting,
  and fine-tuning on a stronger model's trajectories.

---

## 3. For a professor (about 3 minutes, research framing)

> **Question.** Under a fixed model and a strict compute budget, which
> interventions actually improve an LLM software-engineering agent, and how
> can we tell real improvements from noise?
>
> **Setting.** It's a SWE-bench-style benchmark: 129 real issues from four
> Python repositories, graded by the upstream fix's tests. The model is fixed
> (Gemma 4 31B, 4-bit), the budget is 12 GPU-hours for all tasks, and the
> public evaluation set has 58 tasks.
>
> **Method.** I ran 22 agent versions, each differing from its parent in one
> controlled change: a prompt rule, a time or call budget, the thinking
> budget, temperature or base design. Three configurations were resubmitted
> unchanged to estimate run-to-run variance. Locally, I ran paired comparisons
> (same seeded tasks for both versions) on the official harness. I restricted
> the task pool to tasks shown to be gradable in the evaluation environment
> (52 of 129), because environment drift otherwise biases results.
>
> **Findings.**
>
> 1. Run-to-run variance is large compared with typical effects. Identical
>    configurations differed by 0.05 (about 3 tasks out of 58). That is
>    consistent with a community-measured standard deviation of about 1.6
>    tasks. Most prompt-level interventions were indistinguishable from noise.
>    This argues for reporting means over repeated runs, not single
>    leaderboard scores.
> 2. Resource allocation (time and tool calls per task) had larger effects
>    than prompt content, but it is bounded by a hard total-time constraint.
>    Increases had to be validated for wall-clock safety, not only accuracy.
> 3. Error analysis showed localization was mostly solved: the right file in
>    10 of 12 tasks. The dominant error was semantic: the patch was plausible
>    but disagreed with the hidden specification. Issue texts are
>    underspecified compared with the tests.
> 4. A 500-word addition of repository knowledge to the prompt reduced
>    performance. That suggests limits to prompt-based knowledge injection for
>    this model size.
> 5. For parameter-efficient fine-tuning, filtering self-generated successful
>    trajectories to edit actions left very little data (52 examples at 8k
>    context). The base model already assigns near-zero loss to its own
>    successful edits (held-out loss 0.015), so self-distillation of edits
>    alone carries little signal.
>
> **Limitations.** Local paired tests used 12–16 tasks per arm, too small to
> detect effects of 1–2 tasks. The LoRA variant was not evaluated. Public
> leaderboard results come from single runs per version, except the repeated
> configurations.
>
> **Possible research directions:** variance-aware benchmarking for agents
> under compute budgets; test-time verification (generate and rank several
> candidate patches); fine-tuning on stronger-model trajectories or on
> preference pairs from failed attempts.

---

## 4. For an interviewer

### The 60-second answer (STAR)

> **Situation.** Google ran a Kaggle competition with about 1,360 teams: build
> an autonomous agent on their open model, Gemma 4, that fixes real GitHub
> issues in projects like FastAPI and requests, under a 12-hour compute budget
> on 4 GPUs.
>
> **Task.** I competed solo, as a student, to get the highest share of issues
> fixed.
>
> **Action.** I treated it as an engineering and measurement problem rather
> than prompt tweaking:
>
> - I built a local A/B test bench on Kaggle GPUs using the official harness.
> - I found that 60 % of practice tasks couldn't even pass in the evaluation
>   environment, and filtered them out.
> - I shipped 22 versions, each with one change, and tied every change to a
>   failure in my logs.
> - I resubmitted the same agent several times to measure noise.
> - In the last week I built a LoRA fine-tuning pipeline, and found and fixed
>   a data-selection flaw in the public recipe.
>
> **Result.** I took the score from 0.08 to 0.20. The best agent averages
> about 0.19, in range of the top public group at 0.24. Just as important, I
> showed that identical runs vary by ±0.05, which changed how I chose my
> final submissions: by average, not by best single score.

### Questions you will likely get, with honest answers

**"What was your role? Did you write all of this?"**
I designed the experiments, chose every change, ran the tests and made the
decisions. I used AI-assisted engineering: Claude wrote much of the code and
prompts under my direction, and I reviewed and tested everything. I'd describe
it as leading the engineering, not typing every line.

**"What was the hardest problem?"**
Knowing whether a change helped. The leaderboard was too noisy, so I built the
A/B bench and the gradable-task filter. That moved decisions from guessing to
evidence.

**"What failed?"**
- Two versions went over the 12-hour limit and scored nothing. I learned to
  time every budget change before submitting.
- A large prompt addition dropped the score from 0.17 to 0.10.
- My LoRA training didn't finish in time.
- The biggest strategic miss: I focused only on the main leaderboard and
  checked the paper track and the small-model prize too late. Both had far
  fewer competitors. Now I list every prize track and its deadline on day one.

**"What would you do differently?"**
1. Map all prize tracks at the start.
2. Build the evaluation bench in week one, not week four.
3. Use bigger paired test sets.
4. Start fine-tuning earlier, with better data (trajectories from a stronger
   model).

**"Why is this relevant to our role?"**
Pick the line that fits:
- *ML/AI engineer:* building and evaluating LLM agents under real compute limits.
- *MLOps:* reproducible evaluation, GPU serving with vLLM, safety checks before release.
- *Research:* controlled experiments, variance estimation, honest negative results.

**Numbers you can say with confidence:** 22 versions · 0.08 → 0.20 · mean
0.19 over two identical runs · 52 of 129 tasks gradable · right file in 10 of
12, wrong fix in 6 of 12 · 52 → 725 LoRA training examples.

**Final result, said honestly:** "On the hidden private tasks my agent scored
0.15, in a large tie around rank 2,500. The public scores did not carry over:
my best public run (0.20) was my worst private run (0.10). That taught me how
much luck there is in agent benchmarks: no real agent clearly escaped the
0.15–0.22 band, and the preliminary winner got 0.34 by making the tests pass
without fixing the bugs. So I now treat evaluation design and benchmark
integrity as part of the engineering."

**Things not to claim:** a prize or a top ranking, that the LoRA improved
anything (it was never scored), or that the whole agent design was original
(it builds on public Apache-2.0 bundles, which are credited).
