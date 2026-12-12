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
import stat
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


def _preflight_replace_target(path: Path) -> None:
    """Validate one atomic-replace target before any file in a pair changes."""
    path = Path(path)
    _refuse_symlink_target_and_parents(path)
    if os.path.lexists(path):
        try:
            mode = path.lstat().st_mode
        except OSError as exc:
            raise OverwriteConflict(f"replace target is not stat-able: {path}") from exc
        if not stat.S_ISREG(mode):
            raise OverwriteConflict(f"refusing to replace non-file existing artifact: {path}")


def atomic_replace_pair_best_effort(primary_path, primary_bytes, secondary_path, secondary_bytes) -> str:
    """Best-effort coherent replacement of a derived/authoritative pair.

    ``primary_path`` is the authoritative machine-readable artifact and
    ``secondary_path`` is derived output. Both paths are preflighted before
    either is modified: symlink targets (including dangling), symlinked
    parents, and existing non-regular targets are refused with neither file
    changed. The secondary file is replaced first and the authoritative
    primary second, each through the randomized-temp + atomic rename mechanism
    of :func:`atomic_replace_bytes`.

    This is best-effort coherent pair replacement, not cross-file atomicity.
    Each individual file is atomic; readers can transiently observe mixed
    generations, and a crash can leave a mixed pair. The ordering is chosen so
    the authoritative primary artifact is published last. If secondary
    succeeds and primary then fails despite preflight, the underlying error is
    raised and the mixed state is left visible for repair/checking; no hidden
    rollback is attempted.
    """
    primary_path = Path(primary_path)
    secondary_path = Path(secondary_path)
    _preflight_replace_target(primary_path)
    _preflight_replace_target(secondary_path)
    atomic_replace_bytes(secondary_path, secondary_bytes)
    atomic_replace_bytes(primary_path, primary_bytes)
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


def replace_tree_with_staging(staging: Path, output_root: Path) -> None:
    """Replace a regenerable output tree with a fully built staging tree.

    For coherent regenerable diagnostic trees (unlike immutable one-issuance
    evidence, which uses :func:`publish_staged_tree` and refuses any existing
    content): the complete new tree is built in private staging and installed
    in one controlled replacement, so a failed build before publication leaves
    the previous tree byte-for-byte untouched and observers never see a
    partial or mixed generation.

    Closure discipline:
    - a symlink output root is refused even when dangling (``os.path.lexists``
      semantics — ``Path.exists`` alone would let a dangling symlink evade
      closure);
    - any existing parent component that is a symlink or an existing
      non-directory is refused;
    - an existing non-directory output root (regular file, FIFO, ...) is
      refused.

    Installation: an absent root is published with a single ``os.rename``.
    An existing directory is first renamed aside to a fresh unpredictable
    sibling path, then the staging tree is renamed into place; when the
    second rename fails and the final path is absent, the old tree is
    best-effort rolled back before re-raising. The moved-aside tree is
    deleted only after successful installation.

    Honest claim boundary: this is a controlled regenerable-tree replacement
    with a small non-atomic window while the old tree is moved aside — it is
    not multi-tree atomicity, and it does not protect against an active
    attacker racing inside the same parent directory (out of scope, same as
    every helper in this module).
    """
    import shutil as _shutil

    staging = Path(staging)
    output_root = Path(output_root)
    if output_root.is_symlink():
        raise SymlinkTargetRefused(f"refusing symlink output root: {output_root}")
    for parent in (output_root.parent, *output_root.parent.parents):
        if parent.is_symlink():
            raise SymlinkTargetRefused(f"refusing symlink parent component: {parent}")
        if parent.exists() and not parent.is_dir():
            raise OverwriteConflict(f"output root parent component is an existing non-directory: {parent}")
    if os.path.lexists(output_root) and not output_root.is_dir():
        raise OverwriteConflict(f"output root exists and is not a directory: {output_root}")
    if not os.path.lexists(output_root):
        os.rename(staging, output_root)
        return
    fd, moved_aside_name = tempfile.mkstemp(prefix=output_root.name + ".moved-aside-", dir=output_root.parent)
    os.close(fd)
    os.unlink(moved_aside_name)
    moved_aside = Path(moved_aside_name)
    os.rename(output_root, moved_aside)
    try:
        os.rename(staging, output_root)
    except OSError:
        if not os.path.lexists(output_root):
            try:
                os.rename(moved_aside, output_root)
            except OSError:
                pass
        raise
    _shutil.rmtree(moved_aside)


def make_staging_dir(output_dir: Path) -> Path:
    """Create a fresh unpredictable sibling staging directory for tree emission.

    The staging directory is exclusively created in the output parent with a
    randomized name, so no pre-planted contamination can exist inside it.
    """
    output_dir = Path(output_dir)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=output_dir.name + ".staging-", dir=output_dir.parent))


class UntrustedSourceRefused(Exception):
    """A read/copy source failed containment closure and zero bytes were read."""


def read_source_problem(path) -> str | None:
    """Closure problem for reading ``path`` as untrusted child-created data.

    Returns None when every existing component of the path is free of
    symlinks and the final component is a regular file. A symlink anywhere
    in the path, a non-regular final component (FIFO, socket, device,
    directory), or an unresolvable component is a refusal — never a
    sanitize-and-proceed. An absent final path is reported distinctly as
    ``missing:`` so callers with ordinary-absent semantics can distinguish
    it from contamination; absence itself never reads any byte either.

    Scope limitation, same as the write helpers: an active attacker racing
    inside the same directory is out of scope; pre-planted contamination is
    always closed. The check is lexical/lstat-based and deliberately never
    calls ``.resolve()`` on the target, which would erase symlink identity.
    """
    path = Path(path)
    if path.is_symlink():
        return f"read source is a symlink — never followed: {path}"
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            return f"read source parent component is a symlink: {parent}"
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return f"missing: {path}"
    except OSError:
        return f"read source is not stat-able: {path}"
    if not stat.S_ISREG(mode):
        return f"read source is not a regular file: {path}"
    return None


def closed_read_bytes(path) -> bytes:
    """Read a regular file only after no-follow closure; zero bytes on refusal.

    Raises :class:`UntrustedSourceRefused` for any contamination (symlink,
    non-regular, symlinked parent) before a single byte is read — a FIFO or
    device is never opened, so the read cannot hang. Raises
    :class:`FileNotFoundError` for the ordinary-absent case so callers can
    preserve legitimate absent-file semantics. Other IO failures surface as
    ``OSError``.
    """
    path = Path(path)
    problem = read_source_problem(path)
    if problem is not None:
        if problem.startswith("missing:"):
            raise FileNotFoundError(problem)
        raise UntrustedSourceRefused(problem)
    return path.read_bytes()


def copy_file_closed(source, destination, *, preserve_mode: bool = False) -> str:
    """Copy one file across a trust handoff with closure on both ends.

    The source — typically child-created scratch output being handed back to
    the parent — must pass :func:`read_source_problem` closure: no symlink
    component, regular file. Any contamination raises
    :class:`UntrustedSourceRefused` before a single byte is read, so a FIFO
    source cannot hang the copy and a symlink victim is never opened. The
    destination is written with :func:`atomic_write_bytes` — exclusive
    create, never overwriting, never following a symlink — because handoff
    destinations live in fresh parent-controlled scratch/staging trees where
    a pre-existing target is itself contamination. ``preserve_mode=True``
    copies the source permission bits onto the destination for executable
    artifacts. Returns ``"copied"``.
    """
    source = Path(source)
    destination = Path(destination)
    data = closed_read_bytes(source)
    atomic_write_bytes(destination, data)
    if preserve_mode:
        import shutil as _shutil

        _shutil.copymode(source, destination)
    return "copied"


def copy_tree_closed(source_dir, destination) -> str:
    """Copy a whole tree across a trust handoff, scanning before any byte moves.

    The source tree — typically child/agent-produced output being handed
    back to the parent — is walked once with ``os.walk(followlinks=False)``
    before anything is copied. Any symlink or non-regular entry anywhere in
    the tree (including dangling symlinks, empty-directory symlinks, FIFOs,
    sockets, devices) refuses the entire copy with zero bytes read and zero
    bytes written; the walk itself never descends into a symlinked
    directory, so no attacker-controlled listing is ever enumerated. Only
    when the scan is clean are regular files copied, each through
    :func:`copy_file_closed` (mode bits preserved, matching ``shutil.copytree``
    permission behaviour for the regular-file case).

    The destination must not exist at all: handoff destinations live in
    fresh parent-controlled scratch/staging trees, so a pre-existing
    destination is contamination, never a merge target. Returns ``"copied"``.
    """
    import shutil as _shutil

    source_dir = Path(source_dir)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise OverwriteConflict(f"copy destination already exists: {destination}")
    if not source_dir.is_dir() or source_dir.is_symlink():
        raise UntrustedSourceRefused(f"copy source is not a real directory: {source_dir}")
    problems: list[str] = []
    entries: list[tuple[Path, str]] = []  # (absolute source, relpath)
    directories: list[str] = []
    for dirpath, dirnames, filenames in os.walk(source_dir, followlinks=False):
        base = Path(dirpath)
        for name in list(dirnames):
            entry = base / name
            rel = entry.relative_to(source_dir).as_posix()
            if entry.is_symlink():
                problems.append(f"tree entry is a symlink: {rel!r}")
            else:
                directories.append(rel)
        for name in filenames:
            entry = base / name
            rel = entry.relative_to(source_dir).as_posix()
            if entry.is_symlink():
                problems.append(f"tree entry is a symlink: {rel!r}")
                continue
            try:
                mode = entry.lstat().st_mode
            except OSError:
                problems.append(f"tree entry is not stat-able: {rel!r}")
                continue
            if not stat.S_ISREG(mode):
                problems.append(f"tree entry is not a regular file: {rel!r}")
                continue
            entries.append((entry, rel))
    if problems:
        raise UntrustedSourceRefused("; ".join(problems))
    for rel in directories:
        (destination / rel).mkdir(parents=True, exist_ok=True)
    for entry, rel in entries:
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        copy_file_closed(entry, target, preserve_mode=True)
    if not entries and not directories:
        destination.mkdir(parents=True, exist_ok=False)
    return "copied"


def append_bytes_line(path, payload: bytes) -> str:
    """Append exactly one immutable byte line with fail-closed containment.

    Returns ``"created"`` when the ledger did not exist before this append and
    ``"appended"`` when it did. ``payload`` must be nonempty bytes ending in
    exactly one newline, with no other literal newline. No lowercasing,
    normalization, deduplication, stripping, encoding guesswork, or rewriting
    is performed.

    Existing bytes are never truncated or rewritten. A symlink target
    (including dangling), symlinked parent, or existing non-regular target is
    refused before open; FIFOs, sockets, devices and directories are never
    opened. The file is opened once with ``O_WRONLY|O_CREAT|O_APPEND`` and
    ``O_NOFOLLOW`` where available, and cooperating callers are serialized by
    ``fcntl.flock``. A short write is retried until completion. If the
    underlying write fails mid-payload the ledger may contain a partial
    trailing line; the call raises and never reports success. ``O_APPEND``
    prevents overwriting existing bytes, but protection against an active
    malicious non-cooperating writer in the same directory is out of scope.
    No cross-file atomicity, ledger consensus, external anchoring, or
    durability-after-crash guarantee is added. Operator-selected ledger paths
    are not declared trustworthy; only symlink/nonregular redirection and
    write-loop/closure behavior are closed.
    """
    import fcntl

    if not isinstance(payload, (bytes, bytearray)):
        raise ValueError("payload must be bytes")
    payload = bytes(payload)
    if not payload:
        raise ValueError("payload must be nonempty")
    if not payload.endswith(b"\n") or payload.count(b"\n") != 1:
        raise ValueError("payload must be exactly one newline-terminated line")

    path = Path(path)
    existed = os.path.lexists(path)
    _refuse_symlink_target_and_parents(path)
    if existed:
        try:
            mode = path.lstat().st_mode
        except OSError as exc:
            raise SymlinkTargetRefused(f"append target is not stat-able: {path}") from exc
        if not stat.S_ISREG(mode):
            raise SymlinkTargetRefused(f"refusing non-regular append target: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        written = 0
        while written < len(payload):
            count = os.write(fd, payload[written:])
            if count == 0:
                raise OSError("zero-length write while appending ledger line")
            written += count
        return "created" if not existed else "appended"
    finally:
        os.close(fd)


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
