"""Read and parse inputs for closed positive-control execution bundles."""

from __future__ import annotations

import os
import re
import stat
from datetime import datetime
from pathlib import Path

import positive_control_adjudication_common as common


UTC_Z_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", re.ASCII)


class EvidenceReadError(ValueError):
    """An execution evidence input failed the containment or read check."""


def check_input(path: Path) -> None:
    try:
        problems = common.pinned_input_read_problems(path)
    except OSError as exc:
        raise EvidenceReadError(f"evidence input unreadable: {path}: {exc.strerror or exc}") from None
    if problems:
        raise EvidenceReadError("evidence input containment violation: " + "; ".join(problems))


def read_input(path: Path) -> bytes:
    check_input(path)
    try:
        return path.read_bytes()
    except OSError as exc:
        raise EvidenceReadError(f"evidence input unreadable: {path}: {exc.strerror or exc}") from None


def scan_execution_tree(root: Path, allowed_dirs: set[str]) -> list[str]:
    root = root.absolute()
    for path in (*reversed(root.parents), root):
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            raise EvidenceReadError("artifact root missing") from None
        except OSError as exc:
            raise EvidenceReadError(f"artifact scan error: {path}: {exc.strerror or exc}") from None
        if stat.S_ISLNK(mode):
            if path == root:
                raise EvidenceReadError("artifact root is a symlink")
            raise EvidenceReadError(f"artifact root ancestor is a symlink: {path}")
        if not stat.S_ISDIR(mode):
            raise EvidenceReadError(f"artifact path is not a directory: {path}")

    files = []
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in sorted(entries, key=lambda entry: entry.name):
                    path = Path(entry.path)
                    rel = path.relative_to(root).as_posix()
                    mode = entry.stat(follow_symlinks=False).st_mode
                    if stat.S_ISLNK(mode):
                        raise EvidenceReadError(f"symlink in artifact root: {rel}")
                    if stat.S_ISDIR(mode):
                        if rel not in allowed_dirs:
                            raise EvidenceReadError(f"unexpected directories in artifact root: {rel}")
                        stack.append(path)
                    elif stat.S_ISREG(mode):
                        files.append(rel)
                    else:
                        raise EvidenceReadError(f"non-regular artifact entry (FIFO/socket/device): {rel}")
        except OSError as exc:
            raise EvidenceReadError(f"artifact scan error: {current}: {exc.strerror or exc}") from None
    return sorted(files)


def json_object(raw: bytes, label: str, problems: list[str]) -> dict | None:
    try:
        value = common.strict_loads(raw)
    except (ValueError, RecursionError):
        problems.append(f"{label}: malformed or duplicate-key JSON")
        return None
    if not isinstance(value, dict):
        problems.append(f"{label}: root must be an object")
        return None
    return value


def parse_utc_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or UTC_Z_RE.fullmatch(value) is None:
        return None
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return None
