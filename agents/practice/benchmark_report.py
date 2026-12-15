from dataclasses import dataclass


@dataclass(frozen=True)
class TaskResult:                                   # Day 4: a frozen dataclass
    task_id: str
    passed: int
    failed: int
    error: str | None = None                        # Day 1: None = no import error
    tokens: int = 0
    @property
    def status(self) -> str:
        if self.error is not None:
            return "error"
        elif self.failed == 0 and self.passed > 0:
            return "pass"
        else:
            return "fail"
def summarize(results: list[TaskResult], *, min_pass_rate: float = 1.0) -> dict:
    summary = {}
    summary["pass"] = [r.task_id for r in results if r.status == "pass"]
    summary["fail"] = [r.task_id for r in results if r.status == "fail"]
    summary["error"] = [r.task_id for r in results if r.status == "error"]
    summary["pass_rate"] = len(summary["pass"]) / len(results) if results else None
    summary["tokens"] = {s: sum(r.tokens for r in results if r.status == s)
                     for s in {r.status for r in results}}
    summary["ok"] = summary["pass_rate"] is not None and summary["pass_rate"] >= min_pass_rate

    return summary

def default_line(status: str, task_ids: list[str]) -> str:
    return f"{status}: {', '.join(task_ids) or 'none'}"

def format_report(summary: dict, line=None) -> str:
    if line is None:
        line = default_line
    return "\n".join(line(status, summary[status]) for status in ("pass", "fail", "error"))

def main() -> None:
    results = [
        TaskResult("001", passed=3, failed=0, tokens=120),
        TaskResult("002", passed=2, failed=1, tokens=80),
        TaskResult("005", passed=0, failed=0, error="ImportError", tokens=10),
    ]
    print(format_report(summarize(results)))


if __name__ == "__main__":                          
    main()