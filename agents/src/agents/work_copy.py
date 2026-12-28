import os
from pathlib import Path
from shutil import copytree, ignore_patterns


IGNORED_NAMES = {".git", "__pycache__", ".env", ".venv", ".pytest_cache"}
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