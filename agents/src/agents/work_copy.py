import os
from pathlib import Path
from shutil import copytree, ignore_patterns


IGNORED_NAMES = {".git", "__pycache__", ".env", ".venv", ".pytest_cache"}
TEST_SETTINGS_FILES = {
    "conftest.py", "pyproject.toml", "pytest.ini", ".pytest.ini",
    "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg",
}


def make_work_copy(repo_root: Path, target: Path) -> Path:
    if target.exists():
        raise FileExistsError(f"Target path {target} already exists.")
    copytree(repo_root, target, ignore=ignore_patterns(*IGNORED_NAMES), symlinks=True)
    return target

def _files(root: Path) -> dict[str, bytes]:
    """Map each relative path to its content. For a symlink, the content is its target path."""
    files = {}
    for path in root.rglob("*"):
        relative_path = path.relative_to(root)
        if any(part in IGNORED_NAMES for part in relative_path.parts):
            continue
        if path.is_symlink():      # never open the target: it can be outside the repo
            files[relative_path.as_posix()] = b"symlink:" + os.fsencode(os.readlink(path))
        elif path.is_file():
            files[relative_path.as_posix()] = path.read_bytes()
    return files


def changed_files(original: Path, work_copy: Path) -> list[str]:
    before = _files(original)
    after = _files(work_copy)
    paths = before.keys() | after.keys()
    changed = [path for path in paths if before.get(path) != after.get(path)]
    return sorted(changed)


def _is_test_file(path: str) -> bool:
    """Recognize the Python test-file conventions used by this project."""
    parts = Path(path).parts
    name = parts[-1].casefold()
    return (
        "tests" in {part.casefold() for part in parts[:-1]}
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def _is_test_settings_file(path: str) -> bool:
    return Path(path).name.casefold() in TEST_SETTINGS_FILES


def needs_review(original: Path, work_copy: Path) -> bool:
    """Return True when an existing test line was changed or deleted,
    or when a test settings file is new, changed or deleted."""
    before = _files(original)
    after = _files(work_copy)
    for relative in before.keys() | after.keys():
        if _is_test_settings_file(relative) and before.get(relative) != after.get(relative):
            return True
        if not _is_test_file(relative) or relative not in before:
            continue
        if relative not in after:
            return True
        if before[relative].startswith(b"symlink:") or after[relative].startswith(b"symlink:"):
            if before[relative] != after[relative]:
                return True
            continue
        old_lines = before[relative].decode("utf-8", errors="replace").splitlines()
        new_lines = after[relative].decode("utf-8", errors="replace").splitlines()
        remaining = iter(new_lines)
        if not all(line in remaining for line in old_lines):
            return True
    return False
