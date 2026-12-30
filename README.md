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
| Coder | Changes the code, step by step, following the plan | Designed (`agents/notes/coder_design.md`); path-safety checks built |
| Visible tests | The orchestrator runs the repo's own tests after the last step | Next |
| Hidden tests | Prove the result. The agents never see them | 10 tasks written |
| LLM judge | Catches logic errors that code rules cannot see | Planned |
| Control plane (Java, Spring Boot) | Runs the pipeline, stores runs, and shows results | Skeleton only |

## Layout

```
code-and-prove/
├── .env.example                  empty template (.env is gitignored)
├── AGENTS.md                     rules for coding agents in this repo
├── control-plane/                Java 21, Spring Boot, Gradle
│   └── HelloClaude.java          first Claude call in Java (anthropic-java 3.15.0)
├── agents/                       Python 3.15, uv
│   ├── src/agents/               LlmClient, planner, gate, retry loop, coder path checks
│   ├── tests/                    pytest (core and practice tests)
│   ├── practice/                 Python exercises (days 1 to 5, and a combined benchmark report)
│   └── notes/                    planner_prompt_draft.md, coder_design.md
└── benchmark/
    ├── target-repo/              small quotes app the agents will change
    └── tasks/001 to 010/         task.md + hidden_test.py
```

## What is built

**LlmClient** (`agents/src/agents/llm_client.py`) is the only place that calls Claude. Agents never use the SDK directly.

- Model `claude-haiku-5-5`, `max_retries=3`, `timeout_seconds=30`.
- `ask` returns the text; `ask_with_tool` (next bullet) returns the tool input.
- Every call logs the stage (planner, coder, judge), the requested and the returned model id, input and output tokens, cache read and write tokens, latency, and stop reason.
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

**Coder path safety** (`coder_paths.py`) is the first built part of the coder. `check_path_shape` rejects empty and absolute paths and any `..` part. `is_protected` blocks agent and CI config (`.claude/`, `.cursor/`, `.vscode/`, `.github/workflows/`), matched by whole path parts and case-insensitively. `check_writable` rejects writes through symlinks, into folders that do not exist, outside the work copy, to protected paths, and to files outside the current step's allowed list. `write_text_safely` checks and writes in one call with `O_NOFOLLOW`.

The benchmark target is `quotes/calculator.py`: an insurance premium from business type, revenue, and employees, with a minimum premium. Hidden tests:

| Task | Change |
| --- | --- |
| 001 restaurant | New type with a base price of 900 |
| 002 small discount | 10% for 3 or fewer employees, applied before the minimum |
| 003 add-ons | Flood and cyber add-ons, a new parameter, validation, and backward compatibility |
| 004 revenue limit | Reject revenue above $50M; a boundary test |
| 005 pricing config | Design change: constants into a frozen dataclass; existing tests already pass |
| 006 premium breakdown | Design change: one source of truth for the calculation |
| 007 type from string | Case-insensitive names, and a clear error for unknown names |
| 008 max employees | Exact answer, checked against a brute-force solution on 300 random inputs |
| 009 multi-year | Compounding discounts with a 15% cap |
| 010 quote history | A new module with IDs, immutable records and `None` handling |

Every hidden test file was checked against a reference solution: it fails on the unchanged code (except marked guard tests) and passes on a correct change.

**Sandbox limitation:** the current runner keeps hidden test files outside the coder's work copy, but it does not isolate the model or test process from the host machine. Code running in the test process may still search the user's disk for hidden tests. Treat benchmark results as provisional until the runner uses an OS-level sandbox that blocks access to those files.

**Test integrity limitation:** the coder can change product code that runs in the same process as pytest. That code may affect pytest's result, and an OS sandbox alone does not prevent this. The runner marks changes to pytest settings for review, and the judge can inspect the diff. A full fix requires running product code and tests in separate processes with a trustworthy verification boundary.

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

`uv run pytest` runs the core tests (LlmClient, planner, retry loop, coder path checks) and the practice tests. No test calls the API.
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
| Coder agent | Turns a plan into code changes, following `agents/notes/coder_design.md` |
| Runner | Runs the visible tests, then the hidden tests, and produces a pass rate |
| LLM judge (Opus, fresh context) | Catches logic errors that rules cannot; measured on planted-bug tasks |
| Model per stage | Haiku plans, Sonnet codes, Opus judges; cost per stage in the logs |
| Single-agent baseline | Proves whether the extra agents add value |
| Batch mode | Planner and judge calls through the Message Batches API at half price; the coder stays live |
| MCP server | Lets Claude run the benchmark and read results |
| Control plane | Runs the pipeline, stores results, and shows the Java and Spring Boot side |
