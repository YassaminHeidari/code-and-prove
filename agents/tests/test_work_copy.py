#test1: No change gives an empty list.
import pytest


def test_no_change(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    file = repo_root / "file.txt"
    file.write_text("content")
    work_copy = tmp_path / "work"
    from agents.work_copy import make_work_copy, changed_files
    make_work_copy(repo_root, work_copy)
    assert changed_files(repo_root, work_copy) == []


#test2: One new, one changed and one deleted file give three sorted paths.
def test_changed_files(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    file1 = repo_root / "file1.txt"
    file1.write_text("content1")
    file2 = repo_root / "file2.txt"
    file2.write_text("content2")
    work_copy = tmp_path / "work"
    from agents.work_copy import make_work_copy, changed_files
    make_work_copy(repo_root, work_copy)
    # Add a new file
    (work_copy / "file3.txt").write_text("content3")
    # Change an existing file
    (work_copy / "file1.txt").write_text("new content1")
    # Delete an existing file
    (work_copy / "file2.txt").unlink()
    expected = ["file1.txt", "file2.txt", "file3.txt"]
    assert changed_files(repo_root, work_copy) == expected


#test3: A write in the copy does not change the original.
def test_write_in_copy(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    file = repo_root / "file.txt"
    file.write_text("content")
    work_copy = tmp_path / "work"
    from agents.work_copy import make_work_copy, changed_files
    make_work_copy(repo_root, work_copy)
    (work_copy / "file.txt").write_text("new content")
    assert file.read_text() == "content"
    assert changed_files(repo_root, work_copy) == ["file.txt"]


#test4: .env is not in the copy. The fake .env is inside the repo.
def test_env_not_in_copy(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / ".env").write_text("SECRET=123")
    work_copy = tmp_path / "work"
    from agents.work_copy import make_work_copy, changed_files
    make_work_copy(repo_root, work_copy)
    assert not (work_copy / ".env").exists()
    assert changed_files(repo_root, work_copy) == []


#test5: __pycache__ in the original does not appear in the copy or changed_files.
def test_pycache_not_in_changed_files(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    file = repo_root / "file.txt"
    file.write_text("content")
    pycache = repo_root / "__pycache__"
    pycache.mkdir()
    (pycache / "cached.pyc").write_text("cached content")
    work_copy = tmp_path / "work"
    from agents.work_copy import make_work_copy, changed_files
    make_work_copy(repo_root, work_copy)
    assert not (work_copy / "__pycache__").exists()
    assert changed_files(repo_root, work_copy) == []


def test_changed_file_in_subfolder(tmp_path):
    repo_root = tmp_path / "repo"
    (repo_root / "quotes").mkdir(parents=True)
    (repo_root / "quotes" / "calculator.py").write_text("before")
    work_copy = tmp_path / "work"

    from agents.work_copy import make_work_copy, changed_files

    make_work_copy(repo_root, work_copy)
    (work_copy / "quotes" / "calculator.py").write_text("after")

    assert changed_files(repo_root, work_copy) == ["quotes/calculator.py"]


def test_symlink_pointing_outside_repo_stays_a_symlink(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    (repo_root / "linked.txt").symlink_to(outside)
    work_copy = tmp_path / "work"

    from agents.work_copy import _files, make_work_copy, changed_files

    make_work_copy(repo_root, work_copy)

    assert (work_copy / "linked.txt").is_symlink()
    assert b"secret" not in _files(work_copy)["linked.txt"]      # the target file is not read
    assert changed_files(repo_root, work_copy) == []


def test_new_and_changed_symlinks_are_reported(tmp_path):
    # The model's test code can create symlinks, so changed_files must show them
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "a.txt").write_text("a")
    (repo_root / "link.txt").symlink_to("a.txt")
    work_copy = tmp_path / "work"

    from agents.work_copy import make_work_copy, changed_files

    make_work_copy(repo_root, work_copy)
    (work_copy / "link.txt").unlink()
    (work_copy / "link.txt").symlink_to("b.txt")
    (work_copy / "new_broken_link.txt").symlink_to("missing.txt")
    (work_copy / "new_folder_link").symlink_to(tmp_path)

    assert changed_files(repo_root, work_copy) == ["link.txt", "new_broken_link.txt", "new_folder_link"]


def test_files_helper_skips_ignored_names(tmp_path):
    from agents.work_copy import _files

    root = tmp_path / "root"
    root.mkdir()
    (root / "keep.txt").write_bytes(b"keep")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "cached.pyc").write_bytes(b"cache")
    (root / ".git").mkdir()
    (root / "nested").mkdir()
    (root / "nested" / "data.bin").write_bytes(b"data")

    assert _files(root) == {
        "keep.txt": b"keep",
        "nested/data.bin": b"data",
    }


def test_needs_review_allows_new_lines_in_existing_test_file(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    test_file = repo / "test_app.py"
    test_file.write_text("def test_value():\n    assert value == 1\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "test_app.py").write_text(
        "def test_value():\n    assert value == 1\n\ndef test_other():\n    assert True\n"
    )

    assert needs_review(repo, work) is False


def test_needs_review_allows_new_test_before_old_test_with_same_body(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_app.py").write_text("def test_1():\n    assert True\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "test_app.py").write_text(
        "def test_new2():\n    assert True\n\ndef test_1():\n    assert True\n"
    )

    assert needs_review(repo, work) is False


def test_needs_review_flags_reordered_old_lines(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "tests").mkdir()
    old_file = repo / "tests" / "test_order.py"
    old_file.write_text("FIRST = 1\nSECOND = 2\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "tests" / "test_order.py").write_text("SECOND = 2\nFIRST = 1\n")

    assert needs_review(repo, work) is True


def test_needs_review_flags_changed_assertion(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_app.py").write_text("def test_value():\n    assert value == 1\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "test_app.py").write_text("def test_value():\n    assert value == 2\n")

    assert needs_review(repo, work) is True


def test_needs_review_flags_deleted_test_file(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("def test_value():\n    assert True\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "tests" / "test_app.py").unlink()

    assert needs_review(repo, work) is True


def test_needs_review_allows_new_test_file(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "test_new.py").write_text("def test_new():\n    assert True\n")

    assert needs_review(repo, work) is False


@pytest.mark.parametrize("name", [
    "conftest.py",
    "Conftest.py",            # some file systems ignore upper and lower case
    "tests/conftest.py",      # pytest also reads conftest.py in subfolders
    "pyproject.toml",
    "pytest.ini",
    ".pytest.ini",
    "pytest.toml",
    ".pytest.toml",
    "tox.ini",
    "setup.cfg",
])
def test_needs_review_flags_a_new_test_settings_file(tmp_path, name):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / name).write_text("# new settings\n")

    assert needs_review(repo, work) is True


def test_needs_review_ignores_unchanged_test_settings(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\naddopts = ''\n")
    (repo / "conftest.py").write_text("# settings\n")
    (repo / "app.py").write_text("x = 1\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "app.py").write_text("x = 2\n")      # a normal code change

    assert needs_review(repo, work) is False


def test_needs_review_flags_changed_pyproject(tmp_path):
    from agents.work_copy import make_work_copy, needs_review

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\naddopts = ''\n")
    work = tmp_path / "work"
    make_work_copy(repo, work)
    (work / "pyproject.toml").write_text("[tool.pytest.ini_options]\naddopts = '-q'\n")

    assert needs_review(repo, work) is True


@pytest.mark.parametrize("path", [
    "tests/calculator.py",
    "package/tests/fixtures.py",
    "test_calculator.py",
    "calculator_test.py",
    "conftest.py",
    "tests/conftest.py",
])
def test_test_file_detection_covers_common_conventions(path):
    from agents.work_copy import _is_test_file

    assert _is_test_file(path)


@pytest.mark.parametrize("path", ["src/testament.py", "spec/calculator.py"])
def test_test_file_detection_avoids_incidental_name_matches(path):
    from agents.work_copy import _is_test_file

    assert not _is_test_file(path)
