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

## Lessons

- Giving the planner the file **contents** (about 700 more input tokens) made the plan smaller, correct in structure, and faster to produce.
- The **same prompt** gave a correct number in run 2 and a wrong one in run 3. Model output is not deterministic.
- `validate_plan` checks **structure** (paths, tests, steps), not **math**. Wrong expected values need a judge or the hidden tests.
- Idea to try: tell the planner to describe what each test checks, but not to compute expected values.
