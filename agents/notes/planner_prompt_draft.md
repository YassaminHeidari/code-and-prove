# Planner agent: prompt notes

## What I learned, and how the planner uses it

| Chapter | My idea | In the planner agent |
| --- | --- | --- |
| 3. Roles | The role goes in the system prompt | System prompt: "You are a senior engineer who writes implementation plans for a coding pipeline. You never write code." |
| 4. Data and instructions | Inputs that change go in XML tags | The task and the repo files each go in their own tag: `<task>`, `<repo_files>`. The rules stay fixed in the system prompt. |
| 5. Output format | XML tags or JSON for the answer | The plan comes back as JSON with a fixed shape, through the `submit_plan` tool and `tool_choice` (prefill is not supported). |
| 7. Examples | Examples show the exact format | One example of a good plan, for a made-up task, never a benchmark task, so the example does not leak test data. (Not added yet.) |

## Results (Dec 8, 2026)

Task: "Add a new business type, RESTAURANT, with a base price of $900." Model: claude-haiku-5-5.

| | Run 1 | Run 2 | Run 3 |
| --- | --- | --- | --- |
| Prompt | File names only | File contents + 2 new rules | Same as run 2 |
| Steps | 4 | 1 | 1 |
| Wrong file paths | Yes | No | No |
| Code and tests in the same step | No | Yes | Yes |
| Input / output tokens | 1,157 / 1,075 | 1,856 / 920 | 1,856 / 778 |
| Latency | 5.1 s | 4.0 s | 3.2 s |
| `validate_plan` | (not built yet) | (not built yet) | No problems |
| Math in the plan | n/a | Criteria said 1100 and 1600; tests said 1600 (correct) | Said **1400** (wrong: 900 + 500 + 200 = 1600) |

## Results (Dec 9 and 10, 2026)

Same task and model. Prompt changes: run 4 added the rule "describe what each test checks, but do not calculate expected values". Run 5 added gate check 4 (code change without tests). Run 8 added to the `files` description: "If the step adds or changes tests, include the test file here too."

| | Run 4 | Run 5 | Run 6 | Run 7 | Run 8 | Run 9 | Run 10 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Prompt | No-numbers rule | Same | Same | Same | + test file in `files` | Same | Same |
| Steps | Not recorded | Not recorded | Not recorded | Not recorded | 1 | 2 | 1 |
| Code and tests in the same step | No | Not recorded | Not recorded | Not recorded | Yes | No | Yes |
| Test file missing from `files` | Not recorded | Yes | Yes | Yes | No | No | No |
| Input / output tokens | Not recorded | Not recorded | Not recorded | Not recorded | 1,936 / 808 | 1,936 / 806 | 1,936 / 692 |
| Latency | Not recorded | Not recorded | Not recorded | Not recorded | 3.5 s | 3.4 s | 2.8 s |
| `validate_plan` | Check 4 not built yet | Missing test file | Missing test file | Missing test file | No problems | "Step 1 changes code but lists no tests" | No problems |
| Logic | Wrong: "minimum applies to RESTAURANT" (900 > 500, so it cannot) | Same error | Correct | Correct | Correct | Correct | Spec says the tests cover the minimum floor; 900 > 500, so they cannot |
| Wrong numbers | No | No | No | No | No | No | No |

## Results (Dec 11, 2026)

Same task and model. Change: the planner now runs through `plan_with_retries` (up to 3 attempts; `validate_plan` problems go back to the planner in `<previous_plan>` and `<problems>` tags). New system prompt rule: "If there is a `<previous_plan>` with `<problems>`, fix only those problems and keep the rest of the plan."

| | Run 11 | Run 12 | Run 13 |
| --- | --- | --- | --- |
| Prompt | Same as run 8 + retry rule | Same | Same |
| Attempts | 1 | 1 | 1 |
| Result | Accepted | Accepted | Accepted |
| Steps | 1 | 1 | 1 |
| Code and tests in the same step | Yes | Yes | Yes |
| Test file missing from `files` | No | No | No |
| Input / output tokens | 1,972 / 794 | 1,972 / 672 | 1,972 / 733 |
| Latency | 3.6 s | 2.8 s | 3.0 s |
| `validate_plan` | No problems | No problems | No problems |
| Logic | Correct: inputs above the minimum, so the 900 base price shows | Correct: 0 revenue and 0 employees give 900, above the 500 minimum | Correct: same test, and says the minimum fallback does not apply |
| Wrong numbers | No | No | No |

## Lessons

- Giving the planner the file **contents** (about 700 more input tokens) made the plan smaller, correct in structure, and faster to produce.
- The **same prompt** gave a correct number in run 2 and a wrong one in run 3. Model output is not deterministic.
- `validate_plan` checks **structure** (paths, tests, steps), not **math**. Wrong expected values need a judge or the hidden tests.
- Idea to try: tell the planner to describe what each test checks, but not to compute expected values.
- The no-numbers rule worked: no wrong expected values in runs 4 to 10.
- The test file was missing from `files` in 3 of 3 runs (5 to 7). After the `files` description change, it was missing in 0 of 3 (8 to 10).
- Code and tests were split in 1 of 3 runs (run 9). The gate caught it. A retry loop could send the problem back to the planner.
- The minimum-premium logic error came back in a weaker form (run 10). The gate cannot see it. This needs a judge or hidden tests.
- Runs 11 to 13: 3 of 3 plans accepted on the first attempt. The retry path is covered by 3 unit tests (good first plan, bad then good, 3 bad plans raise `PlanRejectedError`) but was not seen in a live run yet. Harder benchmark tasks should trigger retries.
- The retry rule added 36 input tokens to every call (1,936 to 1,972). A retry would roughly double the cost of a plan, because each attempt sends the task, the files, the old plan and the problems again.
- The minimum-premium logic error from runs 4, 5 and 10 did not come back in runs 11 to 13. One task is too small a sample to call it fixed; the benchmark will show more.