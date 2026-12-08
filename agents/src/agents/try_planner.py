import json
import logging

from dotenv import load_dotenv

from agents.planner import make_plan

load_dotenv()
logging.basicConfig(level=logging.INFO)

plan = make_plan(
    task="Add a new business type, RESTAURANT, with a base price of $900.",
    repo_root="../benchmark/target-repo",
    repo_files=[
        "quotes/__init__.py",
        "quotes/calculator.py",
        "tests/test_calculator.py",
    ],
)
print(json.dumps(plan, indent=2))