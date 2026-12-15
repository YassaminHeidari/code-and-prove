import pytest

from benchmark_report import TaskResult, format_report, summarize


def three_results():
    return [
        TaskResult("001", passed=3, failed=0, tokens=120),
        TaskResult("002", passed=2, failed=1, tokens=80),
        TaskResult("005", passed=0, failed=0, error="ImportError", tokens=10),
    ]

def test_status():
    assert TaskResult("001", 3, 0).status == "pass"
    assert TaskResult("002", 2, 1).status == "fail"
    assert TaskResult("005", 0, 0, error="ImportError").status == "error"
    assert TaskResult("009", 0, 0).status == "fail"

def test_summary_three_results():
    results = three_results()
    summary = summarize(results)
    assert summary["pass"] == ["001"]
    assert summary["fail"] == ["002"]
    assert summary["error"] == ["005"]
    assert summary["pass_rate"] == pytest.approx(1/3)
    assert summary["tokens"]["pass"] == 120
    assert summary["tokens"]["fail"] == 80
    assert summary["tokens"]["error"] == 10
    assert summary["ok"] is False

def test_summary_empty_list():
    summary = summarize([])
    assert summary["pass"] == []
    assert summary["fail"] == []
    assert summary["error"] == []
    assert summary["pass_rate"] is None
    assert summary["tokens"] == {}
    assert summary["ok"] is False

def test_min_pass_rate():
    with pytest.raises(TypeError): summarize(three_results(), 0.5)
    assert summarize(three_results(), min_pass_rate=0.3)["ok"] is True

def test_custom_line_function():
    report = format_report(summarize(three_results()), line=lambda status, ids: f"{status}={len(ids)}")
    assert report == "pass=1\nfail=1\nerror=1"
    assert format_report(summarize([])) == "pass: none\nfail: none\nerror: none"