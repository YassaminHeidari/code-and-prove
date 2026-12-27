from os import error, path
from pathlib import Path, PurePosixPath
import os

class PathRejectedError(Exception):
    """A tool path breaks a safety rule. The message is safe to show to the model."""


PROTECTED = [(".claude",), (".cursor",), (".vscode",), (".github", "workflows")]


def check_path_shape(path: str) -> PurePosixPath:
    """Return the path if its shape is allowed.
    Raise PathRejectedError for an empty path, a null character, an absolute path, or any '..' part."""
    
    p = PurePosixPath(path)
    if not path:
        raise PathRejectedError(f"Empty paths are not allowed: {path}")
    if "\0" in path:
        raise PathRejectedError("Paths with a null character are not allowed.")
    if p.is_absolute():
        raise PathRejectedError(f"Absolute paths are not allowed: {path}")
    if ".." in p.parts:
        raise PathRejectedError(f"Paths containing '..' are not allowed: {path}")
    return p


def is_protected(relative: PurePosixPath) -> bool:
    """True if the path starts with one of the PROTECTED prefixes,
    compared by whole path parts and case-insensitively."""
    
    parts = [part.lower() for part in relative.parts]
    for prefix in PROTECTED:
        if parts[:len(prefix)] == list(prefix):
            return True
    return False

def check_writable(work_root: Path, path: str, allowed_files: list[str]) -> Path:
    """Return the real path to write to, or raise PathRejectedError.
    Follows rule 4 of the coder design note."""
    relative = check_path_shape(path)
    allowed = {str(check_path_shape(p)) for p in allowed_files}   # normalize the plan's paths
    root = work_root.resolve()

    target = root / relative
    if target.is_symlink():
        raise PathRejectedError(f"Writing through a symlink is not allowed: {path}")

    try:
        parent = target.parent.resolve(strict=True)
    except FileNotFoundError as error:
        raise PathRejectedError(f"The folder does not exist: {path}") from error
    if not parent.is_relative_to(root):
        raise PathRejectedError(f"The path is outside the work copy: {path}")

    final = parent / target.name
    if is_protected(PurePosixPath(final.relative_to(root).as_posix())):
        raise PathRejectedError(f"Protected paths cannot be changed: {path}")
    if str(relative) not in allowed:                                  # one check, normalized
        raise PathRejectedError(f"Not in this step's allowed files: {path}")
    return final

MAX_READ_BYTES = 100 * 1024

def check_readable(work_root: Path, path: str) -> Path:
    
    relative = check_path_shape(path)
    root = work_root.resolve()
    try:
        target = (root / relative).resolve(strict=True)
    except FileNotFoundError as error:
        raise PathRejectedError(f"File not found: {path}") from error
    except OSError as error:
        raise PathRejectedError(f"Cannot resolve the path: {path}") from error
    if not target.is_relative_to(root):
        raise PathRejectedError(f"The path is outside the work copy: {path}")
    if is_protected(PurePosixPath(target.relative_to(root).as_posix())):
        raise PathRejectedError(f"Protected paths cannot be read: {path}")
    if not target.is_file():
        raise PathRejectedError(f"Not a file: {path}")
    if target.stat().st_size > MAX_READ_BYTES:
        raise PathRejectedError(f"File too large: {path}")
    return target

def write_text_safely(work_root: Path, path: str, content: str, allowed_files: list[str]) -> Path:
    final = check_writable(work_root, path, allowed_files)
    try:
        data = content.encode("utf-8")      # before os.open, because O_TRUNC empties the file
    except UnicodeEncodeError as error:
        raise PathRejectedError(f"The content is not valid UTF-8 text: {path}") from error
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    try:
        fd = os.open(final, flags, 0o644)
    except OSError as error:
        raise PathRejectedError(f"The file changed during the write: {path}") from error
    with os.fdopen(fd, "wb") as file:
        file.write(data)
    return final