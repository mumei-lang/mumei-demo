"""Check the release bundle independently of the working tree and solver."""

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from scripts import package_ymd2ord_public_evidence as bundle

FIXTURE = bundle.FIXTURE
PACK = f"{FIXTURE}/evidence/pack.json"
VERIFIER = "scripts/verify_ymd2ord_evidence.py"


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def blob_sha(payload):
    header = f"blob {len(payload)}\0".encode()
    return hashlib.sha1(header + payload, usedforsecurity=False).hexdigest()


@pytest.fixture(scope="module")
def manifest_bytes():
    return (bundle.ROOT / bundle.MANIFEST).read_bytes()


@pytest.fixture(scope="module")
def archive_bytes(manifest_bytes):
    return bundle.build_bundle(bundle.ROOT, manifest_bytes)


def test_bundle_is_reproducible_and_matches_public_pin(archive_bytes, manifest_bytes):
    assert archive_bytes == bundle.build_bundle(bundle.ROOT, manifest_bytes)
    index = (bundle.ROOT / bundle.MANIFEST).with_name("README.md").read_text()
    assert f"| `ymd2ord.zip` | `{sha256(archive_bytes)}` | {len(archive_bytes)} | `{blob_sha(archive_bytes)}` |" in index


def test_public_index_links_to_the_manifest_revision(manifest_bytes):
    source = json.loads(manifest_bytes)["source_commit"]
    index = (bundle.ROOT / bundle.MANIFEST).with_name("README.md").read_text()
    for entry in (PACK, f"{FIXTURE}/requirements.json", f"{FIXTURE}/mumei/ymd2ord.mm"):
        assert f"https://github.com/mumei-lang/mumei-demo/blob/{source}/{entry})" in index


def test_archive_covers_pack_and_binds_every_members_bytes(archive_bytes, manifest_bytes):
    manifest = json.loads(manifest_bytes)
    pins = {entry["path"]: entry for entry in manifest["files"]}
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        assert archive.namelist() == sorted([bundle.MANIFEST, *pins])
        assert archive.read(bundle.MANIFEST) == manifest_bytes
        for info in archive.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.compress_type == zipfile.ZIP_STORED
            assert info.external_attr >> 16 == 0o100644
        for path, pin in pins.items():
            payload = archive.read(path)
            assert sha256(payload) == pin["sha256"]
            assert len(payload) == pin["bytes"]
            assert blob_sha(payload) == pin["git_blob_sha"]
        for entry in json.loads(archive.read(PACK))["artifacts"]:
            if entry.get("sha256"):
                assert pins[entry["path"]]["sha256"] == entry["sha256"]


def test_packager_rejects_crlf_converted_manifest(manifest_bytes):
    with pytest.raises(ValueError, match="bundle manifest must use LF line endings"):
        bundle.build_bundle(bundle.ROOT, manifest_bytes.replace(b"\n", b"\r\n"))


def test_extracted_bundle_can_be_rechecked_offline(archive_bytes, tmp_path):
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        archive.extractall(tmp_path)
    proc = subprocess.run(
        [sys.executable, VERIFIER, "--json"], cwd=tmp_path, env={"PATH": ""},
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    edges = {edge["name"]: edge["status"] for edge in report["edges"]}
    assert edges["fixture_checker_and_host_observations"] == "established"
    assert edges["decision_application_chain_extension"] == "established"
    assert edges["epoch_ordinal_refinement_chain_validation"] == "established"
    assert edges["mumei_verification"] == "not_established"
    assert edges["mutation_controls"] == "not_established"
    assert edges["agent_spec_quality"] == "not_established"
    assert "host_semantic_equivalence" in {edge["name"] for edge in report["edges_not_established"]}


@pytest.mark.parametrize(("field", "value"), [
    ("sha256", "0" * 64), ("bytes", 0), ("bytes", True), ("git_blob_sha", "0" * 40),
])
def test_wrong_file_pin_fails_closed(manifest_bytes, field, value):
    manifest = json.loads(manifest_bytes)
    manifest["files"][0][field] = value
    with pytest.raises(ValueError, match="bundle pin mismatch"):
        bundle.build_bundle(bundle.ROOT, json.dumps(manifest).encode())


@pytest.mark.parametrize(("change", "error"), [
    ("missing", "does not cover every file"),
    ("duplicate", "unexpected or duplicate"),
    ("traversal", "unexpected or duplicate"),
    ("unrelated", "unexpected or duplicate"),
])
def test_packager_rejects_missing_or_unexpected_members(manifest_bytes, change, error):
    manifest = json.loads(manifest_bytes)
    files = manifest["files"]
    if change == "missing":
        files.pop()
    elif change == "duplicate":
        files.insert(0, files[0].copy())
    elif change == "traversal":
        files[0]["path"] = "../outside"
    else:
        files[0]["path"] = "README.md"
    with pytest.raises(ValueError, match=error):
        bundle.build_bundle(bundle.ROOT, json.dumps(manifest).encode())


@pytest.mark.parametrize(("revision", "error"), [
    ("HEAD", "invalid ymd2ord bundle manifest"),
    ("0" * 40, "ensure the pinned source commit is available"),
])
def test_packager_requires_available_immutable_commit(manifest_bytes, revision, error):
    manifest = json.loads(manifest_bytes)
    manifest["source_commit"] = revision
    with pytest.raises(ValueError, match=error):
        bundle.build_bundle(bundle.ROOT, json.dumps(manifest).encode())


def test_cli_writes_new_path_without_overwriting(archive_bytes, tmp_path):
    output = tmp_path / "evidence.zip"
    assert bundle.main(["--output", str(output)]) == 0
    assert output.read_bytes() == archive_bytes
    assert bundle.main(["--output", str(output)]) == 1
    assert output.read_bytes() == archive_bytes


def test_observed_report_is_bound_to_the_analysis():
    index_dir = (bundle.ROOT / bundle.MANIFEST).parent
    report = (index_dir / "recheck.json").read_bytes()
    index = (index_dir / "README.md").read_text()
    analysis_path, = bundle.ROOT.glob("docs/analysis/*-ymd2ord-public-evidence-recheck.md")
    row = f"| `recheck.json` | `{sha256(report)}` | {len(report)} | `{blob_sha(report)}` |"
    assert row in index
    assert row in analysis_path.read_text()
    assert json.loads(report)["candidate"] == "dateutil.tz._tzfile._CalendarOffset._ymd2ord"
