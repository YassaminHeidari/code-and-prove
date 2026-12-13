# Rules for coding agents in this repo

- Never read, print or commit `.env`. Secrets go only in `.env`; `.env.example` stays empty.
- Python code lives in `agents/`. Run tests with `uv run pytest` from `agents/`. Tests never call the real API: use the fake SDK pattern in `tests/test_llm_client.py`.
- Never edit files under `benchmark/tasks/`. The hidden tests are the proof; changing them is cheating.
- Every code change comes with a test in the same change.
- Keep functions small, use type hints, and use `None` defaults instead of mutable defaults.