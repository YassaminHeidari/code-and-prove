from review_runs import summerize_runs

def test_all_tests_passed() :
    runs = [
        {"run": 4, "problems": None},
        {"run": 8, "problems": []},
        {"run": 9, "problems": ["Step 1: it changes code but lists no tests."]},
        {"run": 10, "problems": []},
        {"run": 11, "problems": ["Step 1: ...", "Step 2: ..."]},
    ]   
    assert summerize_runs(runs) == {
        "not_checked": [4],
        "passed": [8, 10],
        "failed": {9: 1, 11: 2},
    }

def test_empty_tests():
    runs = []
    assert summerize_runs(runs) == {
        "not_checked": [],
        "passed": [],
        "failed": {},
    }

def test_empty_problems_is_passed_not_unchecked():
    runs = [
        {"run": 1, "problems": None},
        {"run": 2, "problems": []},
    ]
    result = summerize_runs(runs)
    assert result["passed"] == [2]
    assert result["not_checked"] == [1]