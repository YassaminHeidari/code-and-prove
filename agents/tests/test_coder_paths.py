import os

import pytest
from pathlib import Path, PurePosixPath

from agents.coder_paths import MAX_READ_BYTES, PathRejectedError, check_path_shape, check_readable, is_protected, check_writable, write_text_safely


@pytest.mark.parametrize("path, reason", [
    ("", "Empty"),
    ("/etc/passwd", "Absolute"),
    ("../../.env", r"\.\."),
    ("quotes/../../x", r"\.\."),
    ("quotes/a\0b.py", "null character"),
])
def test_bad_paths_are_rejected(path, reason):
    with pytest.raises(PathRejectedError, match=reason):
        check_path_shape(path)


@pytest.mark.parametrize("path", [
    ".claude/settings.json",
    ".github/workflows/ci.yml",
    ".GitHub/Workflows/ci.yml",
])
def test_protected_paths(path):
    assert is_protected(PurePosixPath(path))
    assert not is_protected(PurePosixPath("quotes/calculator.py"))
    assert not is_protected(PurePosixPath(".github/workflows-old/config.yml"))

@pytest.mark.parametrize("path", [
    "quotes/calculator.py",
    ".github/workflows-old/config.yml",
])
def test_not_protected_paths(path):
    assert not is_protected(PurePosixPath(path))


def make_work_copy(tmp_path):
    work = tmp_path / "work"
    (work / "quotes").mkdir(parents=True)
    (work / "quotes" / "calculator.py").write_text("x = 1")
    (work / ".github" / "workflows").mkdir(parents=True)
    (work / ".github" / "workflows" / "ci.yml").write_text("on: push")
    return work


def test_allowed_existing_file(tmp_path):
    work = make_work_copy(tmp_path)
    result = check_writable(work, "quotes/calculator.py", ["quotes/calculator.py"])
    assert result == (work / "quotes" / "calculator.py").resolve()


def test_file_not_in_allowed_list(tmp_path):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="Not in this step"):
        check_writable(work, "quotes/calculator.py", ["quotes/other.py"])


def test_protected_even_if_allowed(tmp_path):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="Protected"):
        check_writable(work, ".github/workflows/ci.yml", [".github/workflows/ci.yml"])


def test_new_file_in_existing_folder_is_allowed(tmp_path):
    work = make_work_copy(tmp_path)
    result = check_writable(work, "quotes/history.py", ["quotes/history.py"])
    assert result == (work / "quotes" / "history.py").resolve()


def test_new_folder_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="folder does not exist"):
        check_writable(work, "newdir/x.py", ["newdir/x.py"])


def test_symlink_to_outside_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    (tmp_path / "outside.py").write_text("secret")
    (work / "quotes" / "evil.py").symlink_to(tmp_path / "outside.py")
    with pytest.raises(PathRejectedError, match="symlink"):
        check_writable(work, "quotes/evil.py", ["quotes/evil.py"])


def test_symlink_to_protected_file_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    ci = work / ".github" / "workflows" / "ci.yml"
    (work / "quotes" / "alias.yml").symlink_to(ci)
    with pytest.raises(PathRejectedError, match="symlink"):
        check_writable(work, "quotes/alias.yml", ["quotes/alias.yml"])
    assert ci.read_text() == "on: push"


def test_folder_symlink_to_outside_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    (work / "quotes_link").symlink_to(outside)
    with pytest.raises(PathRejectedError, match="outside the work copy"):
        check_writable(work, "quotes_link/x.py", ["quotes_link/x.py"])

def test_equivalent_paths_are_allowed(tmp_path):
    work = make_work_copy(tmp_path)
    result = check_writable(work, "./quotes//calculator.py", ["quotes/calculator.py"])
    assert result == (work / "quotes" / "calculator.py").resolve()


def test_allowed_list_is_normalized(tmp_path):
    work = make_work_copy(tmp_path)
    result = check_writable(work, "quotes/calculator.py", ["./quotes/calculator.py"])
    assert result == (work / "quotes" / "calculator.py").resolve()

def test_write_text_safely(tmp_path):
    work = make_work_copy(tmp_path)
    path = "quotes/calculator.py"
    content = "x = 42"
    allowed_files = [path]
    result_path = write_text_safely(work, path, content, allowed_files)
    assert result_path == (work / path).resolve()
    assert result_path.read_text() == content

def test_check_readable_normal_file(tmp_path):
    """A normal file inside the root returns the resolved path"""
    work = make_work_copy(tmp_path)
    file_path = work / "quotes" / "calculator.py"
    file_path.write_text("x = 42")
    result = check_readable(work, "quotes/calculator.py")
    assert result == file_path.resolve()

def test_check_readable_protected_file_is_rejected(tmp_path):
    """A protected file is rejected for reading."""
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="Protected"):
        check_readable(work, ".github/workflows/ci.yml")


@pytest.mark.parametrize("path, reason", [
    ("", "Empty"),
    ("/etc/passwd", "Absolute"),
    ("../../.env", r"\.\."),
])
def test_check_readable_bad_paths_are_rejected(tmp_path, path, reason):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match=reason):
        check_readable(work, path)


def test_check_readable_missing_file_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="File not found"):
        check_readable(work, "quotes/missing.py")


def test_check_readable_folder_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    with pytest.raises(PathRejectedError, match="Not a file"):
        check_readable(work, "quotes")


def test_check_readable_oversized_file_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "quotes" / "big.py").write_bytes(b"x" * (MAX_READ_BYTES + 1))
    with pytest.raises(PathRejectedError, match="File too large"):
        check_readable(work, "quotes/big.py")


def test_check_readable_file_at_size_limit_is_allowed(tmp_path):
    work = make_work_copy(tmp_path)
    limit_file = work / "quotes" / "limit.py"
    limit_file.write_bytes(b"x" * MAX_READ_BYTES)
    assert check_readable(work, "quotes/limit.py") == limit_file.resolve()


def test_check_readable_symlink_to_protected_file_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    (work / ".claude").mkdir()
    (work / ".claude" / "settings.json").write_text("{}")
    (work / "quotes" / "alias.json").symlink_to(work / ".claude" / "settings.json")
    with pytest.raises(PathRejectedError, match="Protected"):
        check_readable(work, "quotes/alias.json")


def test_check_readable_symlink_to_outside_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    (tmp_path / "outside.py").write_text("secret")
    (work / "quotes" / "evil.py").symlink_to(tmp_path / "outside.py")
    with pytest.raises(PathRejectedError, match="outside the work copy"):
        check_readable(work, "quotes/evil.py")

def test_check_readable_symlink_inside_root_is_allowed(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "quotes" / "link.py").symlink_to(work / "quotes" / "calculator.py")
    result = check_readable(work, "quotes/link.py")
    assert result == (work / "quotes" / "calculator.py").resolve()

def test_check_readable_symlink_loop_is_rejected(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "quotes" / "a.py").symlink_to(work / "quotes" / "b.py")
    (work / "quotes" / "b.py").symlink_to(work / "quotes" / "a.py")
    with pytest.raises(PathRejectedError, match="Cannot resolve"):
        check_readable(work, "quotes/a.py")


def test_invalid_unicode_is_rejected_and_the_file_does_not_change(tmp_path):
    (tmp_path / "app.py").write_text("x = 1")
    with pytest.raises(PathRejectedError, match="not valid UTF-8"):
        write_text_safely(tmp_path, "app.py", "x = '\ud800'", ["app.py"])
    assert (tmp_path / "app.py").read_text() == "x = 1"
