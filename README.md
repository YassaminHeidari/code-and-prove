# CodeAndProve

CodeAndProve writes code and proves that it works before it merges.

Most AI coding tools generate code and hope that it is correct. CodeAndProve is verification-first: every step of the pipeline has a check, and nothing passes on trust. The final proof is hidden tests that the agents never see.

The project is a place to practice the skills AI companies hire for: building with LLM APIs, agent design, evaluation, and ordinary engineering habits (tests, logging, measured results).

## Pipeline

```
task.md ──► Planner ──► validate_plan (gate) ──► Coder ──► visible tests ──► hidden tests / judge ──► report
               ▲               │
               └── problems ◄──┘   (retry, max 3 attempts)
```

| Stage | What it does | Status |
| --- | --- | --- |
| Planner | Reads the task and the repo files, and returns a structured plan | Built |
| Gate (`validate_plan`) | Checks the plan's structure with rules in code (4 checks) | Built |
| Retry loop | Sends gate problems back to the planner, up to 3 attempts | Built, unit-tested |
| Coder | Changes the code, step by step, following the plan | Next |
| Visible tests | Runs the repo's own tests after each step | Next |
| Hidden tests | Prove the result. The agents never see them | 3 tasks written |
| LLM judge | Catches logic errors that code rules cannot see | Planned |
| Control plane (Java, Spring Boot) | Runs the pipeline, stores runs, and shows results | Skeleton only |

## Layout

```
code-and-prove/
├── .env.example                  empty template (.env is gitignored)
├── control-plane/                Java 21, Spring Boot, Gradle
│   └── HelloClaude.java          first Claude call in Java (anthropic-java 3.15.0)
├── agents/                       Python 3.15, uv
│   ├── src/agents/               LlmClient, planner, gate, retry loop
│   ├── tests/                    pytest: 18 core tests + 21 practice tests
│   ├── practice/                 Python exercises (days 1 to 3)
│   └── notes/planner_prompt_draft.md
└── benchmark/
    ├── target-repo/              small quotes app the agents will change
    └── tasks/001 to 003/         task.md + hidden_test.py
```

## What is built

**LlmClient** (`agents/src/agents/llm_client.py`) is the only place that calls Claude. Agents never use the SDK directly.

- Model `claude-haiku-5-5`, `max_retries=3`, `timeout_seconds=30`.
- `ask` returns the text and logs model, tokens, latency, and stop reason.
- `ask_with_tool` forces one tool with `tool_choice` and returns the tool input as a dict.
- `stop_reason == "max_tokens"` raises `TruncatedResponseError`, so a cut-off plan is never used.
- Tests inject `sdk_client`. No test calls the API.

**Planner** (`planner.py`) is a senior engineer who writes plans and never code. The system prompt has eight rules taken from measured runs: exact paths, code and tests in the same step, no read-only steps, no calculated expected values, and on a retry, fix only the listed problems. `make_plan` puts the task and the full file contents in `<task>` and `<file path="...">`. A retry adds `<previous_plan>` and `<problems>`.

**Gate** (`validate_plan`) is four checks in code, with no LLM:

1. The plan has at least one step.
2. Every file is in the allowed list.
3. A step that lists tests also lists a `tests/` file.
4. A step that changes code also lists tests.

**Retry loop** (`plan_with_retries`) allows 3 attempts and logs each one (`Planner attempt 2 of 3: 1 problems`). After three bad plans it raises `PlanRejectedError`. A rejected plan never reaches the next stage.

The benchmark target is `quotes/calculator.py`: an insurance premium from business type, revenue, and employees, with a minimum premium. Hidden tests:

| Task | Change |
| --- | --- |
| 001 RESTAURANT | New type with a base price of 900 |
| 002 small discount | 10% for 3 or fewer employees, applied before the minimum |
| 003 add-ons | Flood and cyber add-ons, a new parameter, validation, and backward compatibility |

Each hidden test file fails on the current code. Guard tests, which pass before and after the change, are marked as guards.

## Measured results

13 live planner runs on the RESTAURANT task, model `claude-haiku-5-5`. Full tables are in `agents/notes/planner_prompt_draft.md`.

| What changed | Effect |
| --- | --- |
| File names → file contents in the prompt (run 1 → 2) | 4 steps with wrong paths → 1 correct step; faster |
| Rule: do not calculate expected values (run 4) | Wrong numbers (1400 instead of 1600) gone in runs 4 to 13 |
| Gate check 4 | Caught "code without tests" every time it happened |
| `files` description: include the test file (run 8) | Missing test file: 3 of 3 runs → 0 of 3 |
| Retry loop (runs 11 to 13) | 3 of 3 accepted on the first attempt; about 2,000 input and 700 output tokens; about 3 s per plan |

Lessons from those runs:

1. Giving the model the real file contents fixes more than any rule does.
2. The same prompt gives different results. Measure over many runs.
3. Code checks catch structure. A plan can pass every rule and still be wrong. The minimum-premium confusion came back in runs 4, 5, and 10, which is why hidden tests and a judge are in the pipeline.
4. A clear failure is better than hidden bad output. That is why `PlanRejectedError` exists.
5. A prompt change has a cost. The retry rule added 36 tokens to every call.

## How to run

Python tests do not call the API. Live commands need `ANTHROPIC_API_KEY` in a repo-root `.env` (copy `.env.example`).

```bash
cd agents
uv sync
uv run pytest
uv run pytest --cov=agents --cov-report=term-missing
```

39 tests: 18 core (9 `LlmClient`, 9 planner, including the retry loop against a fake SDK) and 21 practice tests. Coverage on the core modules was 99% on Dec 9.

Live calls (they spend tokens):

```bash
cd agents
uv run python -m agents.hello_claude
uv run python -m agents.try_planner
```

`try_planner` plans benchmark task 001 against `benchmark/target-repo` and prints the accepted plan, or `PlanRejectedError`.

Visible tests for the quotes app, and a hidden task (hidden tests fail until the coder implements the task):

```bash
cd benchmark/target-repo
uv run --project ../../agents pytest tests
uv run --project ../../agents pytest ../tasks/001-restaurant/hidden_test.py
```

Java control plane (skeleton plus the first Claude call). `HelloClaude` reads `ANTHROPIC_API_KEY` from the environment, not from `.env`:

```bash
set -a && source .env && set +a
cd control-plane
./gradlew test
./gradlew runHelloClaude
```

## Roadmap

| Next | Why |
| --- | --- |
| Benchmark tasks 4 to 10 | Harder tasks should trigger real retries and show the gate's value |
| Coder agent | Turns a plan into code changes |
| Runner | Applies changes, runs the visible tests, then the hidden tests, and produces a pass rate |
| LLM judge | Catches logic errors that rules cannot |
| Control plane | Runs the pipeline, stores results, and shows the Java and Spring Boot side |
| Benchmark report | One table: pass rate, retries, tokens, and cost per task |
