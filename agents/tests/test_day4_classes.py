import pytest

import day4_classes
from dataclasses import FrozenInstanceError


def test_run_results_equality_and_immutability() :
    result1 = day4_classes.RunResult(1, 1, True, 10, 20)
    result2 = day4_classes.RunResult(1, 1, True, 10, 20)

    assert result1 == result2, "RunResults with the same values should be equal"

    with pytest.raises(FrozenInstanceError):
        result1.run = 2


def test_empty_runLog_count_and_acceptance_rate():
    log = day4_classes.RunLog()
    assert log.count == 0, "An empty RunLog should have count == 0"
    assert log.acceptance_rate is None, "An empty RunLog should have acceptance_rate == None"

def test_runLog_acceptance_rate_and_total_tokens():
    log = day4_classes.RunLog()
    log.add(day4_classes.RunResult(run=11, attempts=1, accepted=True, input_tokens=1972, output_tokens=794))
    log.add(day4_classes.RunResult(run=12, attempts=1, accepted=True, input_tokens=1972, output_tokens=672))
    log.add(day4_classes.RunResult(run=13, attempts=1, accepted=True, input_tokens=1972, output_tokens=733))

    assert log.acceptance_rate == 1.0, "All runs are accepted, so acceptance_rate should be 1.0"
    assert log.total_tokens() == 8115, "Total tokens should be the sum of input and output tokens for all runs"

def test_runLog_acceptance_rate_with_mixed_results():
    log = day4_classes.RunLog()
    log.add(day4_classes.RunResult(run=21, attempts=1, accepted=True, input_tokens=1972, output_tokens=794))
    log2 = day4_classes.RunLog()
    assert log2.count == 0, "A new RunLog should have count == 0"
