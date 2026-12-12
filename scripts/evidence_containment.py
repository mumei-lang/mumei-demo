"""Canonical closed-world containment helpers for generated-output writes.

Shared fail-closed primitives for scripts that write generated evidence or
reports: strict POSIX relative-path validation, output-root confinement,
symlink/overwrite refusal, and atomic writes through randomized exclusively
created temporary siblings. Design invariants:

- never follow a symlink, never overwrite differing bytes, never leave a
  partial target behind (a crash mid-write yields no target at all);
- temporary siblings use ``tempfile.mkstemp`` randomized unique names with
  ``O_CREAT | O_EXCL`` semantics — a predictable temp name that must be
  unlinked first would reopen a TOCTOU symlink-follow write window, so
  pre-existing temp files are never unlinked or reused;
- the final link step is ``os.link``, an atomic exclusive create: a target
  that appears concurrently fails rather than overwriting;
- anything ambiguous is rejected, never sanitized into acceptance.

Scope limitation: the atomicity and no-overwrite guarantees assume the output
root is a private, controlled directory. An active attacker with write access
to the same directory can always race validation-versus-use on any filesystem
API; close that by constraining directory ownership/permissions, not by
adding more checks here.
"""

from __future__ import annotations

import os
import posixpath
import tempfile
from pathlib import Path


def strict_relpath(value):
    """Return a validated confined POSIX relative path, or None when unsafe.

    The value must be a non-empty string without absolute/drive/tilde
    prefixes, backslashes or NUL bytes, no empty/``.``/``..`` components, and
    it must already be in normalized form (``posixpath.normpath`` is a
    no-op). Anything else — a traversal, a symlink-ambiguity carrier, or
    merely sloppy input — is rejected rather than repaired, because
    normalization decisions belong to the producer, not to the consumer
    guessing intent.
    """
    if not isinstance(value, str) or not value:
        return None
    if value.startswith(("/", "~")):
        return None
    if len(value) >= 2 and value[1] == ":":
        return None
    if "\\" in value or "\x00" in value:
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if posixpath.normpath(value) != value:
        return None
    return value


def strict_relpath_prefixed(value, prefixes):
    """strict_relpath additionally confined to one of the allowed prefixes."""
    rel = strict_relpath(value)
    if rel is None:
        return None
    if not any(rel.startswith(prefix) for prefix in prefixes):
        return None
    return rel


def path_has_symlink_component(path: Path) -> bool:
    """True when any existing component of the path is a symlink."""
    path = Path(path)
    for component in (path, *path.parents):
        if component.is_symlink():
            return True
    return False


def write_target_problems(root, rel) -> list[str]:
    """Fail-closed problems for writing ``rel`` inside ``root``; never writes.

    Checks, in order: the relative path itself is strict; the resolved target
    stays inside the resolved root; the target is not a symlink; no parent
    component is a symlink or an existing non-directory file. Returns an
    empty list when the write may proceed.
    """
    problems: list[str] = []
    root = Path(root)
    if strict_relpath(rel) is None:
        return [f"write target is not a strict contained POSIX relpath: {rel!r}"]
    try:
        resolved_root = root.resolve()
    except (OSError, RuntimeError):
        return [f"write root unresolvable (symlink loop or IO error): {root!r}"]
    target = root / rel
    try:
        resolved = target.resolve()
    except (OSError, RuntimeError):
        return [f"write target unresolvable (symlink loop or IO error): {rel!r}"]
    if not str(resolved).startswith(str(resolved_root) + "/"):
        return [f"write target escapes the output root: {rel!r}"]
    if target.is_symlink():
        problems.append(f"write target is a symlink — never followed: {rel!r}")
    parts = rel.split("/")
    for depth in range(1, len(parts)):
        parent = root / "/".join(parts[:depth])
        if parent.is_symlink():
            problems.append(f"write target parent component is a symlink: {'/'.join(parts[:depth])!r}")
            break
        if parent.exists() and not parent.is_dir():
            problems.append(f"write target parent component is an existing file: {'/'.join(parts[:depth])!r}")
            break
    return problems


class OverwriteConflict(Exception):
    """The write target already exists with differing bytes."""


class SymlinkTargetRefused(Exception):
    """The write target is a symlink and is never followed."""


def _refuse_symlink_target_and_parents(path: Path) -> None:
    if path.is_symlink():
        raise SymlinkTargetRefused(f"refusing symlink output path: {path}")
    # Every existing parent component must be a real directory: a symlinked
    # ancestor silently redirects the write outside the intended root, and a
    # symlink loop must surface as refusal rather than a deferred crash.
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            raise SymlinkTargetRefused(f"refusing symlink parent component: {parent}")


def atomic_write_bytes(path, data, private: bool = False) -> str:
    """Write ``data`` to ``path`` atomically, never overwriting existing bytes.

    Returns ``"written"``. The bytes land in a randomized ``mkstemp``
    temporary sibling (unpredictable name, exclusively created, never a
    pre-existing file) and are atomically linked into place with ``os.link``,
    which fails rather than overwriting when the target exists or appears
    concurrently. A crash mid-write leaves only the randomized orphan temp,
    never a partial target.

    ``private=True`` keeps the mkstemp owner-only 0o600 mode for sensitive
    output (answer keys, ground truth, private templates); the default
    produces a standard world-readable 0o644 artifact mode. Neither mode is
    ever looser than owner-only for private material.

    Raises :class:`OverwriteConflict` when the target already exists,
    :class:`SymlinkTargetRefused` when it is a symlink, and ``OSError`` for
    underlying filesystem failures.
    """
    path = Path(path)
    _refuse_symlink_target_and_parents(path)
    if path.exists():
        raise OverwriteConflict(f"write target already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp-containment")
    try:
        if not private:
            os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        try:
            os.link(tmpname, path)
        except FileExistsError:
            if path.is_symlink():
                raise SymlinkTargetRefused(f"refusing symlink output path: {path}") from None
            raise OverwriteConflict(f"write target appeared concurrently: {path}") from None
    finally:
        try:
            os.unlink(tmpname)
        except OSError:
            pass
    return "written"


def atomic_replace_bytes(path, data, private: bool = False) -> str:
    """Atomically replace ``path`` with ``data`` for regenerable outputs.

    Distinct from :func:`atomic_write_bytes`: this is the canonical helper
    for outputs whose explicit semantics allow replacement (user-supplied
    report/score/template paths, distribution zips) — never for immutable
    evidence, which must use write-once-or-identical. The bytes land in a
    randomized ``mkstemp`` sibling and are atomically renamed over the target
    with ``os.replace``, so a crash never leaves a partial target and no
    pre-existing temp is ever reused. A symlink target or symlinked parent is
    refused rather than followed (the symlink itself is never replaced
    either — silent redirection is worse than refusal). ``private=True``
    keeps owner-only 0o600 mode.

    Scope limitation: an active same-directory racing attacker is out of
    scope (the output root is assumed to be a private controlled directory);
    pre-planted symlinks and non-regular files are always closed.
    """
    path = Path(path)
    _refuse_symlink_target_and_parents(path)
    if path.exists() and not path.is_file():
        raise OverwriteConflict(f"refusing to replace non-file existing artifact: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp-containment")
    try:
        if not private:
            os.fchmod(fd, 0o644)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmpname, path)
    finally:
        try:
            os.unlink(tmpname)
        except OSError:
            pass
    return "written"


def write_bytes_once_or_identical(path, data, private: bool = False) -> str:
    """Fail-closed write-once: tolerate identical regeneration, refuse drift.

    Returns ``"written"`` or ``"identical"``. A differing pre-existing target
    is never overwritten; a symlink target is never followed. New bytes are
    written atomically via :func:`atomic_write_bytes`. ``private=True``
    keeps owner-only 0o600 mode for sensitive evidence.
    """
    path = Path(path)
    if path.is_symlink():
        raise SymlinkTargetRefused(f"refusing symlink output path: {path}")
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            raise SymlinkTargetRefused(f"refusing symlink parent component: {parent}")
    if path.exists():
        if not path.is_file():
            raise OverwriteConflict(f"refusing to overwrite non-file existing artifact: {path}")
        if path.read_bytes() == data:
            return "identical"
        raise OverwriteConflict(f"refusing to overwrite differing existing artifact: {path}")
    try:
        return atomic_write_bytes(path, data, private=private)
    except OverwriteConflict:
        # lost the creation race: re-evaluate instead of assuming drift
        if path.is_symlink():
            raise SymlinkTargetRefused(f"refusing symlink output path: {path}") from None
        if path.is_file() and path.read_bytes() == data:
            return "identical"
        raise
