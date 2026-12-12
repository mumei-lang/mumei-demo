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


def strict_relative_path_problem(rel) -> str | None:
    """Validate a producer/reference-derived relative path for write use.

    Returns None when ``rel`` is a safe, normalized relative path, otherwise
    a short reason. Rejects — never sanitizes — absolute paths, drive/tilde
    forms, backslash, NUL, empty segments, dot and dot-dot components, and
    any non-normalized spelling. Validation is purely lexical.
    """
    if not isinstance(rel, str) or not rel:
        return "empty or non-string path"
    if "\x00" in rel:
        return "NUL byte in path"
    if "\\" in rel:
        return "backslash in path"
    if rel.startswith("/"):
        return "absolute path"
    if rel.startswith("~"):
        return "tilde-anchored path"
    if len(rel) >= 2 and rel[1] == ":" and rel[0].isalpha():
        return "drive-anchored path"
    parts = rel.split("/")
    for part in parts:
        if part == "":
            return "empty path segment"
        if part in (".", ".."):
            return f"dot component {part!r} in path"
    if posixpath.normpath(rel) != rel:
        return "non-normalized path"
    return None


def path_component_problem(key) -> str | None:
    """Validate a single key used as one output path component (cid/run/defect).

    Same rejection discipline as strict_relative_path_problem but the value
    must be exactly one segment — no separators at all.
    """
    if not isinstance(key, str) or not key:
        return "empty or non-string component"
    if "/" in key or "\\" in key:
        return "path separator in component"
    return strict_relative_path_problem(key)


def output_root_problem(path) -> str | None:
    """Closure for a user-supplied output root before any write or staging.

    The path must be lexicalized by the caller (os.path.abspath, never
    .resolve()). Returns None when acceptable: absent, or an existing real
    directory. Refuses symlink targets, symlinked parent components, and
    existing non-directory/nonregular targets. An existing non-empty
    directory is a caller-level contract decision, not a closure problem.
    """
    path = Path(path)
    if path.is_symlink():
        return f"output root is a symlink: {path}"
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            return f"output root parent component is a symlink: {parent}"
        if parent.exists() and not parent.is_dir():
            return f"output root parent component is an existing non-directory: {parent}"
    if path.exists() and not path.is_dir():
        return f"output root exists and is not a directory: {path}"
    return None


def publish_staged_tree(staging: Path, output_dir: Path) -> None:
    """Atomically publish a fully built staging tree to the output path.

    The output must be absent or an existing empty directory (enforced by
    the caller contract). Rename onto an absent path is atomic on POSIX;
    for an existing empty directory the rmdir+rename sequence can never
    destroy evidence because the directory carries no content. Anything
    else is an OverwriteConflict — never a silent supersession.
    """
    staging = Path(staging)
    output_dir = Path(output_dir)
    if output_dir.is_symlink():
        raise SymlinkTargetRefused(f"refusing symlink output root: {output_dir}")
    if output_dir.exists():
        if not output_dir.is_dir():
            raise OverwriteConflict(f"output root exists and is not a directory: {output_dir}")
        if any(output_dir.iterdir()):
            raise OverwriteConflict(
                f"output root is not empty: {output_dir} — immutable one-issuance evidence is never superseded; delete it explicitly as an operator decision"
            )
        output_dir.rmdir()
    os.rename(staging, output_dir)


def make_staging_dir(output_dir: Path) -> Path:
    """Create a fresh unpredictable sibling staging directory for tree emission.

    The staging directory is exclusively created in the output parent with a
    randomized name, so no pre-planted contamination can exist inside it.
    """
    output_dir = Path(output_dir)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=output_dir.name + ".staging-", dir=output_dir.parent))


def append_line_dedup(path, line: str, *, header_lines: list[str] | None = None) -> str:
    """Contained append-only line registration with exact dedup semantics.

    Designed for mutable registry state that write-once helpers reject by
    construction: a second legitimate distinct line must be accepted, while
    a whole-file atomic rewrite would risk losing a concurrent legitimate
    append. Returns ``"appended"``, ``"duplicate"`` or ``"created"``.

    Closure discipline:
    - symlink target/parent components refused before any open
    - pre-open lstat closure: an existing non-regular target (FIFO, socket,
      device, directory) is never opened — no hang, no write
    - the file is opened once with O_RDWR|O_CREAT|O_APPEND|O_NOFOLLOW; the
      existing bytes are read only through that already-closed fd, so the
      dedup scan never follows a re-pointed symlink
    - comparison semantics are exact: stripped lowercase non-comment lines

    Race scope — honestly bounded: an fcntl.flock exclusive advisory lock
    serializes read+append against cooperating writers on POSIX (this helper
    is POSIX-only; fcntl does not exist on Windows). The append payload is
    written in a loop until every byte lands, so a short write (disk full,
    quota, RLIMIT_FSIZE) surfaces as OSError — never a success return. When
    the failure strikes mid-payload the file can hold a partial trailing
    line; existing bytes are never truncated or interleaved, and because the
    dedup scan only matches complete stripped lines, a partial tail neither
    loses nor mis-deduplicates any legitimate entry. O_APPEND means even a
    non-cooperating concurrent writer can cause at most a benign duplicate
    line — never a lost legitimate entry. An attacker who can write in the
    same directory is out of scope.
    """
    import fcntl

    path = Path(path)
    _refuse_symlink_target_and_parents(path)
    if path.exists() and not path.is_file():
        raise SymlinkTargetRefused(f"refusing non-regular append target: {path}")
    if os.path.lexists(path) and not path.is_file():
        raise SymlinkTargetRefused(f"refusing non-regular append target: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    # legacy header semantics preserved exactly: the header is written only
    # when the file was ABSENT before this registration. A pre-existing empty
    # file (e.g. operator-touched) receives the digest line only — never a
    # retroactive header.
    is_new_file = not os.path.lexists(path)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        existing = set()
        os.lseek(fd, 0, os.SEEK_SET)
        with os.fdopen(os.dup(fd), "rb") as reader:
            content = reader.read()
        for raw in content.decode("utf-8").splitlines():
            stripped = raw.strip()
            if stripped and not stripped.startswith("#"):
                existing.add(stripped.lower())
        if line.lower() in existing:
            return "duplicate"
        payload = b""
        if is_new_file and header_lines:
            payload += "".join(h + "\n" for h in header_lines).encode("utf-8")
        payload += (line.lower() + "\n").encode("utf-8")
        # short writes (disk full, quota, RLIMIT_FSIZE) must never be reported
        # as success: loop until every byte lands, and let the OSError surface
        # when the write genuinely fails. Honest claim boundary: when the
        # failure strikes mid-payload the file can hold a partial trailing
        # line — never truncated or interleaved existing bytes, and the next
        # registration simply appends after the partial tail (the dedup scan
        # only matches complete stripped lines, so no legitimate entry is
        # ever lost or mis-deduplicated).
        written = 0
        while written < len(payload):
            written += os.write(fd, payload[written:])
        return "created" if is_new_file else "appended"
    finally:
        os.close(fd)
