import pytest
from pathlib import PurePosixPath

from agents.coder_paths import PathRejectedError, check_path_shape, is_protected


@pytest.mark.parametrize("path, reason", [
    ("", "Empty"),
    ("/etc/passwd", "Absolute"),
    ("../../.env", r"\.\."),
    ("quotes/../../x", r"\.\."),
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