# Coder agent: design

Status: design, Dec 15, 2026. Not built yet.

## Goal

The coder turns one accepted plan (from `plan_with_retries`) into code changes in a copy of the target repo. The coder's claims are never trusted: the orchestrator computes the changed files and runs the tests itself.

## 1. Inputs and output

**Input:** an accepted plan, the repo root, the allowed files for each step.

**Work:** one coder run per plan step, in order, in the same work copy.

**Output:** a `CoderResult` (frozen dataclass) with:

- `status`, one of:
  - `done`: every step finished, and the orchestrator's final test run passed
  - `tests_failed`: the model finished every step, but the orchestrator's final test run failed
  - `aborted`: the model called `finish(abort)`
  - `out_of_budget`: a round limit or the token budget was reached
  - `error`: an infrastructure or execution failure (for example a cut-off response, repeated invalid tool calls, repeated test timeouts)
- `failed_step`: the step number that stopped the run, or `None`
- `reason`: why the run did not reach `done`, or `None`
- `changed_files`: computed by comparing the work copy with the original repo, not from the model's summary or tool history. When a later step fails, it includes the earlier steps' changes.
- `visible_tests`: passed and failed counts, and the failure summary, from the orchestrator's final test run
- `coverage`: test coverage, only when the status is `done`
- `needs_review`: `True` if existing test lines were changed or deleted, or if a test settings file is new, changed or deleted
- `rounds`: rounds per step
- `input_tokens`, `output_tokens`: totals over all steps and rounds

## 2. Tools

Four tools, each with a JSON schema (the same shape as MCP tools, so they can become MCP tools later):

| Tool | Input | What it does |
| --- | --- | --- |
| `read_file` | `path` | Returns the file content (see the read check in section 4) |
| `write_file` | `path`, `content` | Replaces the whole file, or creates a new one (see the write check in section 4) |
| `run_tests` | none | Runs one fixed `pytest` command in the work copy, with a timeout; returns the summary and the failures |
| `finish` | `status` (`done` or `abort`), `summary` | Ends the current step. `abort` is the honest way out when the step cannot be done. |

**Why there is no general `run_command` tool:** the sandbox limits the damage when something goes wrong, but the tool list is the first wall (defense in depth). With a shell, the model could bypass the file checks (for example, edit a test with `echo`), act on instructions injected through repo content, send data out if there is network access, or start processes that waste resources. Four typed tools mean every action is checked, logged and testable.

**Purpose of `run_tests`:** feedback while the model iterates, not proof. Its result never decides the status; only the orchestrator's final run does. To keep it bounded and controlled:

- **Bounded:** a timeout for each run, and at most 5 `run_tests` calls per step. A further call returns `is_error: true` with "Test-run limit reached for this step."
- **Controlled, not fully repeatable:** the tool and the orchestrator's final run use the same fixed command and the same environment: no cache between runs (`-p no:cacheprovider`) and a fixed hash seed (`PYTHONHASHSEED=0`). No network once the sandbox exists (section 4). This reduces differences between runs, but it cannot remove them when tests use other random sources, the current time or outside state.
- **The same truth, twice:** if the model's last `run_tests` passed but the final run fails, record both results. That points to a flaky test or an environment difference, and it is worth investigating.

**Later:** a replace tool (`path`, `old_text`, `new_text`) for large files. It fails if `old_text` is not found or occurs more than once, and it uses the same write check.

## 3. The loop

For each step:

1. Send the step, the allowed files, the tools, and a short summary of the earlier steps (what changed and why).
2. If `stop_reason == "tool_use"`: run the tool calls **in order**, one at a time (no parallel execution, so reads, writes and test runs cannot race).
3. If a tool call fails, stop the batch. The next message has exactly one `tool_result` for **every** `tool_use` id: the failed call gets `is_error: true` with the error, and each later call gets `is_error: true` with "Skipped because an earlier tool call failed." The Messages API requires this, and a test checks it as an invariant.
4. Repeat until the model calls `finish`, or a limit is reached.

**Limits:**

- Rounds: at most 15 per step.
- Test runs: at most 5 `run_tests` calls per step (see section 2).
- Tokens: one budget for the whole task, counted over all steps and rounds. A single response cannot be stopped midway (`max_tokens` caps each response), so the total is checked after each response; if it is over the budget, the run stops with `out_of_budget`.
- Invalid tool input: return `is_error: true` with a clear message so the model can correct itself; the round counts. Invalid calls are counted one by one, **for each step**: a valid tool call resets the count to 0, and so does the start of a new step. After 3 invalid calls in a row in one step: `error`.
- Test timeouts: a timeout returns `is_error: true`. After 2 timeouts in one step: `error`.
- A cut-off answer: `LlmClient` raises `TruncatedResponseError`; the coder catches it and ends with `error`.

**Step completion:** `finish(done)` completes only the current step; the orchestrator then starts the next step. After the **last** step, the orchestrator runs the fixed test command once. Only that result counts: pass gives `done`, fail gives `tests_failed`. Then come the hidden tests and the judge.

**A failed step stops the plan** (fail-fast). `CoderResult` records the step number and the reason. Later steps would build on incomplete work.

## 4. Safety rules (in code, not only in the prompt)

1. **Work on a copy:** copy `target-repo` into a temporary folder for each run. The original never changes.

2. **Shared shape check:** `check_path_shape(path)` rejects absolute paths and any path with a `..` part. Both the read check and the write check call it first, so they can never use different shape rules.

3. **Protected paths:** `.claude/`, `.cursor/`, `.vscode/`, `.github/workflows/` (agent and CI config can run code when a folder is opened; see the AI Hulud campaign, Dec 2026). `is_protected(path)` is shared by both checks:
   - It takes the **resolved** path, relative to the work copy, as a list of path parts (`relative_path.parts`).
   - It compares those parts with each protected prefix, also as path parts, **case-insensitively**. The case-insensitive comparison is the policy, whatever the file system does (some volumes are case-sensitive, many macOS volumes are not).
   - Matching is by whole path parts: `.github/workflows/ci.yml` is protected, `.github/workflows-old/config.yml` is not.

4. **Write check:** `check_writable(path)` is used by `write_file` and by the later replace tool. In order:
   1. `check_path_shape(path)`.
   2. Build the **unresolved** target inside the work copy (`work_root / path`). If it exists and `is_symlink()` is true, reject it. This is checked **before** anything is resolved, and it also catches broken symlinks.
   3. Resolve the **parent folder** (`Path.resolve(strict=True)`), including symlinks. It must already exist, and it must be inside the work copy (`is_relative_to(work_root)`). The coder cannot create new folders.
   4. Build the final target as the resolved parent plus the file name, and check that it is inside the work copy.
   5. Reject it if `is_protected` is true for the final target.
   6. Reject it unless it is in the **current** step's `files`, even if earlier steps changed other files.
    **Known limit (time of check vs. time of use):** `write_text_safely` checks and writes in one call and opens the file with `O_NOFOLLOW`, so a symlink placed at the file itself is refused. A parent folder swapped between the check and the open is not fully prevented. The risk is low because the work copy is private to one run and tool calls run one at a time; the sandbox (later) removes it.

5. **Read check:** `check_readable(path)` is used by `read_file`. In order:
   1. `check_path_shape(path)`.
   2. Resolve the full path, including symlinks (`Path.resolve(strict=True)`). If it does not exist: the tool error "File not found".
   3. Reject it unless it is inside the work copy (`is_relative_to(work_root)`).
   4. Reject it if `is_protected` is true for the resolved path, so a symlink alias to `.claude/settings.json` is caught too.
   5. Reject folders, with the tool error "Not a file", and files larger than 100 KB.

   Reads are **not** limited to the current step's `files`: the coder may need other files for context.

6. **Hidden tests stay outside the copy:** `benchmark/tasks/` is never copied, so it cannot be read or changed.

7. **`run_tests` runs one fixed command,** with a timeout. Later: no network in the sandbox.

8. **Test edits are marked, not blocked:** the coder may add tests. If it changes or deletes existing test lines, or adds, changes or deletes a test settings file (`conftest.py`, `pyproject.toml`, `pytest.ini` and similar), `needs_review` is `True`, and the result cannot be accepted without a human review.

## 5. Model and cost

`LlmClient(model="claude-sonnet-5-5", stage="coder")`, always live (each round needs the result of the round before). Tokens are logged for each round and summed in `CoderResult`.

## 6. Tests (no API calls)

A fake SDK returns a list of answers in order.

**The loop:**

1. `read_file` → `write_file` → `run_tests` → `finish(done)` for every step, and the final test run passes: `done`, and `changed_files` comes from the diff.
2. The model never calls `finish`: `out_of_budget` after 15 rounds.
3. `finish(abort)`: `aborted`, with the reason.
4. Two tool calls in one answer, and the first fails: the second gets the "skipped" result, and every `tool_use` id has exactly one result.
5. Every step finishes with `done`, but the orchestrator's final test run fails: `tests_failed`, with the test summary.
6. 3 invalid tool calls in a row: `error`. 2 invalid calls, then a valid call, then 2 invalid calls: no `error` (the count was reset).
7. The coder changes an existing test line: `needs_review` is `True`.
8. Step 2 fails: `failed_step` is 2, and `changed_files` still includes step 1's changes.
9. A 6th `run_tests` call in one step: the tool returns the limit error, and no test run starts.

**Write check:**

10. `write_file` to a file that is not in the step's files: rejected, and the file does not change.
11. `write_file` to `.github/workflows/ci.yml`: rejected as a protected path, even if it is in the step's files.
12. `write_file` to `.GitHub/Workflows/ci.yml` (different capital letters): rejected as a protected path.
13. `write_file` to `.github/workflows-old/config.yml` (if it is in the step's files): allowed, because matching is by whole path parts.
14. `write_file` through a symlink in the work copy that points outside it: rejected, and nothing outside the copy changes.
15. `write_file` to a symlink in the work copy that points to `.claude/settings.json`: rejected, and the protected file does not change.
16. `write_file` to an existing file that is a symlink, even one that points inside the work copy: rejected.
17. `write_file` to a new file in an existing folder in the step's files: allowed. To a file in a folder that does not exist: rejected.

**Read check:**

18. `read_file` rejects `../../.env` (a `..` part), `/etc/passwd` (an absolute path), and a symlink that points to `.claude/settings.json` (a protected path, through an alias).
19. `read_file` on a file that does not exist returns "File not found", and on a folder returns "Not a file". Both are tool errors, not crashes.

## 7. Decisions and open questions

**Decided:**

- One coder run per step, in the same work copy, with a summary of the earlier steps.
- `finish(done)` completes only the current step; the final test run happens once, after the last step.
- A failed step stops the plan by default.
- The orchestrator's own final test run is the only test result that counts.
- `changed_files` comes from a diff, not from the model.
- Test edits set `needs_review`; they do not stop the run.
- `run_tests` is feedback for the model; it never decides the status.
- Reads stay inside the work copy and skip protected paths; they are not limited to the step's files.
- Reads and writes share one shape check and one protected-path check; protected paths are matched by whole path parts, case-insensitively, on the resolved path.

**Open:**

- Later: send a failed step back to the planner with the reason (replan), with the same retry pattern as `plan_with_retries`.
- How large is the token budget per task? Set it from real runs.
- How well does the test-edit check tell new tests apart from changed ones? Decide after real runs whether it should stop the run.
- New folders: `write_file` creates files only in existing folders. `validate_plan` should reject plans whose files need a new folder (check 5). If real tasks need new folders, design a separate, bounded folder-creation tool later.