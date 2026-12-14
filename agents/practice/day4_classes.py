from dataclasses import dataclass


@dataclass(frozen=True)
class RunResult:
    run: int
    attempts: int
    accepted: bool
    input_tokens: int
    output_tokens: int


class RunLog:
    """Collects RunResults. Each RunLog has its own list."""
    def __init__(self):
        self._results = []

    def add(self, result: RunResult) -> None:
        self._results.append(result)

    @property
    def count(self) -> int: 
        return len(self._results)

    @property
    def acceptance_rate(self) -> float | None:
        """Share of accepted runs, from 0.0 to 1.0. None if there are no runs."""
        if self.count == 0:
            return None
        accepted_count = sum(1 for result in self._results if result.accepted)
        return accepted_count / self.count

    def total_tokens(self) -> int:
        return sum(r.input_tokens + r.output_tokens for r in self._results)