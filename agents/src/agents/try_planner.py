import json
import logging

from dotenv import load_dotenv
from pathlib import Path

from agents.planner import make_plan, validate_plan

load_dotenv()
logging.basicConfig(level=logging.INFO)
REPO_ROOT = Path(__file__).resolve().parents[3] / "benchmark" / "target-repo"
FILES = [
    "quotes/__init__.py",
    "quotes/calculator.py",
    "tests/test_calculator.py",
]
plan = make_plan(
    task="Add a new business type, RESTAURANT, with a base price of $900.",
    repo_root=str(REPO_ROOT),
    repo_files=FILES,
)
print(json.dumps(plan, indent=2))

problems = validate_plan(plan, allowed_files=FILES)
print("Plan problems:", problems or "none")