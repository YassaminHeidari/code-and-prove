from pathlib import PurePosixPath


class PathRejectedError(Exception):
    """A tool path breaks a safety rule. The message is safe to show to the model."""


PROTECTED = [(".claude",), (".cursor",), (".vscode",), (".github", "workflows")]


def check_path_shape(path: str) -> PurePosixPath:
    """Return the path if its shape is allowed.
    Raise PathRejectedError for an empty path, an absolute path, or any '..' part."""
    
    p = PurePosixPath(path)
    if not path:
        raise PathRejectedError(f"Empty paths are not allowed: {path}")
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