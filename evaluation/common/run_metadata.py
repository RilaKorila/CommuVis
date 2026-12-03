from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: Path) -> str:
    """Return the file's SHA-256 digest as lowercase hexadecimal."""
    digest = hashlib.sha256()
    with path.open("rb") as input_file:
        for chunk in iter(lambda: input_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_commit(explicit_commit: str | None) -> str:
    """Return the configured source commit, defaulting to unknown."""
    if explicit_commit:
        return explicit_commit
    return "unknown"
