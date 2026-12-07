Chapter	Your idea	In the planner agent
3. Roles	The role goes in the system prompt	System prompt: "You are a senior engineer who writes implementation plans for a coding pipeline. You never write code."
4. Data and instructions	Inputs that change go in XML tags	The task, the repo file list and the repo rules each go in their own tag: <task>, <repo_files>, <repo_rules>. The rules stay fixed, and the tags change for each task.
5. Output format	XML tags or JSON for the answer	The plan comes back as JSON with a fixed shape. Prefill is gone, so you get it with a tool and a JSON schema, which is today's next lesson.
7. Examples	Examples show the exact format	One example of a good plan, for a made-up task, not a benchmark task, so the example does not leak test data

