import day2_collections as files_not_allowed


def test_all_files_allowed():
    assert files_not_allowed.files_not_allowed(
        steps=[{"files": ["b.py", "a.py"]}, {"files": ["c.py"]}],
        allowed_files=["a.py", "b.py", "c.py"],
    ) == []


def test_same_bad_file_in_two_steps():
    assert files_not_allowed.files_not_allowed(
        steps=[{"files": ["a.py"]}, {"files": ["a.py"]}],
        allowed_files=["b.py"],
    ) == ["a.py"]


def test_two_bad_files():
    assert files_not_allowed.files_not_allowed(
        steps=[{"files": ["a.py"]}, {"files": ["b.py"]}],
        allowed_files=["c.py"],
    ) == ["a.py", "b.py"]
    

