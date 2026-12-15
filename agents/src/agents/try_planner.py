import json
import logging
from pathlib import Path

from dotenv import load_dotenv

from agents.llm_client import LlmClient
from agents.planner import PlanRejectedError, plan_with_retries

REPO_ROOT = Path(__file__).resolve().parents[3] / "benchmark" / "target-repo"
FILES = [
    "quotes/__init__.py",
    "quotes/calculator.py",
    "tests/test_calculator.py",
]

def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO)    

    try:
        plan = plan_with_retries(
            task="Add a new business type, RESTAURANT, with a base price of $900.",
            repo_root=str(REPO_ROOT),
            repo_files=FILES,
            client=LlmClient(stage="planner"),
        )
        print(json.dumps(plan, indent=2))
        print("Plan accepted.")
    except PlanRejectedError as error:
        print("Plan rejected after all attempts:", error)

if __name__ == "__main__":
    main()