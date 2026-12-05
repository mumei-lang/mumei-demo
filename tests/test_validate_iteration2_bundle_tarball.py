"""Regression tests for iteration-2 bundle tarball structural validation."""
import io
import json
import subprocess
import tarfile
import hashlib
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "validate_iteration2_bundle_tarball.py"


def make_tarball(tmp_path: Path, files: dict[str, bytes], root: str = "bundle") -> Path:
    out = tmp_path / "test.tar.gz"
    with tarfile.open(out, "w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(f"{root}/{name}")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return out


def pinned(files: dict[str, bytes]) -> bytes:
    return json.dumps({"files": [
        {"path": n, "sha256": hashlib.sha256(b).hexdigest()}
        for n, b in files.items() if n != "PINNED_SOURCE.json"
    ]}).encode()


def run_validator(tarball: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", str(SCRIPT), str(tarball)],
                          capture_output=True, text=True, timeout=120)


def test_valid_flat_tarball_passes(tmp_path):
    files = {"generation_evidence.json": b'{"ok":true}', "a.txt": b"hello"}
    files["PINNED_SOURCE.json"] = pinned(files)
    tb = make_tarball(tmp_path, files)
    r = run_validator(tb)
    assert r.returncode == 0, f"valid tarball must pass: {r.stdout[-400:]}"


def test_missing_generation_evidence_fails_closed(tmp_path):
    files = {"a.txt": b"hello"}
    files["PINNED_SOURCE.json"] = pinned(files)
    tb = make_tarball(tmp_path, files)
    r = run_validator(tb)
    assert r.returncode != 0, "missing generation evidence must fail closed"


def test_nested_bundle_copy_fails_closed(tmp_path):
    files = {"generation_evidence.json": b"{}", "inner/bundle/generation_evidence.json": b"{}", "a.txt": b"x"}
    files["PINNED_SOURCE.json"] = pinned({"generation_evidence.json": b"{}", "a.txt": b"x"})
    tb = make_tarball(tmp_path, files)
    r = run_validator(tb)
    assert r.returncode != 0, "nested bundle copy must fail closed"


def test_digest_mismatch_fails_closed(tmp_path):
    files = {"generation_evidence.json": b"{}", "a.txt": b"tampered"}
    files["PINNED_SOURCE.json"] = pinned({"generation_evidence.json": b"{}", "a.txt": b"original"})
    tb = make_tarball(tmp_path, files)
    r = run_validator(tb)
    assert r.returncode != 0, "digest mismatch must fail closed"


def test_undeclared_file_fails_closed(tmp_path):
    files = {"generation_evidence.json": b"{}", "a.txt": b"x", "extra.txt": b"undeclared"}
    files["PINNED_SOURCE.json"] = pinned({"generation_evidence.json": b"{}", "a.txt": b"x"})
    tb = make_tarball(tmp_path, files)
    r = run_validator(tb)
    assert r.returncode != 0, "undeclared file must fail closed"
