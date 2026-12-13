import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_layout_spec_manifest as builder  # noqa: E402
import build_schema_registry as registry_builder  # noqa: E402

MANIFEST_ID = "mumei-demo.layout-spec-manifest/v0"
REGISTRY_ID = "mumei-demo.schema-registry/v0"
MANIFEST = "schemas/layout-spec-manifest.json"
REGISTRY = "schemas/registry.json"
SELF_SPEC = "docs/schemas/layout-spec-manifest-v0.md"
SHARED_SPEC = "docs/iteration2/shared layout.md"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def registry_row(schema_id, path, raw, status="active"):
    return {
        "id": schema_id,
        "owner": ["scripts/producer.py"],
        "layout_spec": path,
        "layout_spec_sha256": sha256(raw),
        "status": status,
        "registered_at_commit": "1" * 40,
    }


def write_registry(root, registry):
    raw = json.dumps(registry).encode("utf-8")
    (root / REGISTRY).write_bytes(raw)
    return raw


@pytest.fixture
def handoff(tmp_path):
    root = tmp_path / "repo"
    (root / REGISTRY).parent.mkdir(parents=True)
    specs = {SELF_SPEC: b"# Manifest\n", SHARED_SPEC: "# Café\r\n".encode()}
    for rel, raw in specs.items():
        path = root / rel
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
    registry = {
        "schema": REGISTRY_ID,
        "phase": "fixture",
        "entries": [
            registry_row("mumei-demo.z/v0", SHARED_SPEC, specs[SHARED_SPEC], "frozen"),
            registry_row(MANIFEST_ID, SELF_SPEC, specs[SELF_SPEC]),
            registry_row("mumei-demo.a/v2", SHARED_SPEC, specs[SHARED_SPEC], "deprecated"),
        ],
    }
    write_registry(root, registry)
    return root, registry


def test_committed_manifest_covers_actual_registry_and_spec_bytes(tmp_path):
    registry_raw = (ROOT / REGISTRY).read_bytes()
    registry = {row["id"]: row for row in json.loads(registry_raw)["entries"]}
    raw = (ROOT / MANIFEST).read_bytes()
    manifest = json.loads(raw)
    assert set(manifest) == {"schema", "registry", "entries"}
    assert manifest["schema"] == MANIFEST_ID
    assert manifest["registry"] == {"path": REGISTRY, "sha256": sha256(registry_raw), "bytes": len(registry_raw)}
    assert [row["schema_id"] for row in manifest["entries"]] == sorted(registry)
    assert len({row["layout_spec"] for row in manifest["entries"]}) < len(registry)
    assert registry[MANIFEST_ID]["layout_spec"] == SELF_SPEC
    assert registry[MANIFEST_ID]["owner"] == [
        "scripts/build_layout_spec_manifest.py", "scripts/build_schema_registry.py",
    ]
    for row in manifest["entries"]:
        registered = registry[row["schema_id"]]
        if registered["layout_spec"] is None:
            assert registered["layout_spec_sha256"] is None
            assert row == {
                "schema_id": registered["id"], "layout_spec": None,
                "layout_spec_sha256": None, "layout_spec_bytes": None,
            }
            continue
        spec = (ROOT / registered["layout_spec"]).read_bytes()
        assert row == {
            "schema_id": registered["id"],
            "layout_spec": registered["layout_spec"],
            "layout_spec_sha256": sha256(spec),
            "layout_spec_bytes": len(spec),
        }
        assert registered["layout_spec_sha256"] == row["layout_spec_sha256"]
    assert raw == (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_layout_spec_manifest.py"), "--check"],
        cwd=tmp_path, capture_output=True, text=True, timeout=10, check=True,
    )
    assert "layout spec manifest current" in result.stdout


def test_each_shared_spec_is_read_once_and_digests_cover_raw_bytes(handoff, monkeypatch):
    root, registry = handoff
    reads = []
    read = builder.closed_read_bytes

    def track(path):
        reads.append(path.relative_to(root).as_posix())
        return read(path)

    monkeypatch.setattr(builder, "closed_read_bytes", track)
    first = json.loads(builder.build_manifest(root))
    assert reads == [REGISTRY, SHARED_SPEC, SELF_SPEC]
    assert [row["schema_id"] for row in first["entries"]] == [
        "mumei-demo.a/v2", MANIFEST_ID, "mumei-demo.z/v0"
    ]
    raw = (root / SHARED_SPEC).read_bytes()
    assert first["entries"][0] == {
        "schema_id": "mumei-demo.a/v2", "layout_spec": SHARED_SPEC,
        "layout_spec_sha256": sha256(raw), "layout_spec_bytes": len(raw),
    }
    assert first["entries"][-1] == {**first["entries"][0], "schema_id": "mumei-demo.z/v0"}
    registry["entries"].reverse()
    registry_raw = write_registry(root, registry)
    second = json.loads(builder.build_manifest(root))
    assert second["entries"] == first["entries"]
    assert second["registry"]["sha256"] == sha256(registry_raw) != first["registry"]["sha256"]


def test_switches_regenerate_check_without_writing_and_repair_drift(handoff, capsys):
    root, _ = handoff
    output = root / MANIFEST
    assert builder.main(["--check"], root=root) == 1
    assert not output.exists()
    assert "layout spec manifest drift — run scripts/build_schema_registry.py" in capsys.readouterr().err
    assert builder.main([], root=root) == 0
    expected = output.read_bytes()
    stamp = output.stat()
    assert builder.main(["--check"], root=root) == 0
    assert output.read_bytes() == expected
    assert (output.stat().st_ino, output.stat().st_mtime_ns) == (stamp.st_ino, stamp.st_mtime_ns)
    output.write_bytes(expected + b"\n")
    assert builder.main(["--check"], root=root) == 1
    assert output.read_bytes() == expected + b"\n"
    assert builder.main([], root=root) == 0
    assert output.read_bytes() == expected
    unexpected = json.loads(expected)
    unexpected["extra"] = False
    payload = (json.dumps(unexpected, indent=2, sort_keys=True) + "\n").encode("utf-8")
    output.write_bytes(payload)
    assert builder.main(["--check"], root=root) == 1
    assert output.read_bytes() == payload


def test_registry_byte_change_alone_invalidates_manifest(handoff, capsys):
    root, _ = handoff
    assert builder.main([], root=root) == 0
    output = root / MANIFEST
    original = output.read_bytes()
    registry = root / REGISTRY
    registry.write_bytes(registry.read_bytes() + b"\n")
    assert builder.main(["--check"], root=root) == 1
    assert "manifest drift" in capsys.readouterr().err
    assert output.read_bytes() == original


def test_registry_write_refreshes_both_files_and_inventories_new_unpinned_schema(handoff, monkeypatch, capsys):
    root, registry = handoff
    git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, text=True).strip()
    monkeypatch.setenv("GIT_DIR", git_dir)
    monkeypatch.setattr(registry_builder, "ROOT", root)
    monkeypatch.setattr(registry_builder, "ARTIFACT_RESIDENT_SCHEMAS", {})
    scripts = root / "scripts"
    scripts.mkdir()
    producer = scripts / "producer.py"
    producer.write_text("\n".join(f"S{i} = {row['id']!r}" for i, row in enumerate(registry["entries"])))

    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py"])
    assert registry_builder.main() == 0
    reg_path, manifest_path = root / REGISTRY, root / MANIFEST
    old_registry, old_manifest = reg_path.read_bytes(), manifest_path.read_bytes()
    new_id = "mumei-demo.unpinned-fixture/v0"
    producer.write_text(producer.read_text() + f"\nNEW_SCHEMA = {new_id!r}\n")
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py", "--check"])
    assert registry_builder.main() == 1
    assert "schema registry drift — run scripts/build_schema_registry.py" in capsys.readouterr().err
    assert (reg_path.read_bytes(), manifest_path.read_bytes()) == (old_registry, old_manifest)

    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py"])
    assert registry_builder.main() == 0
    raw_registry, raw_manifest = reg_path.read_bytes(), manifest_path.read_bytes()
    assert raw_registry != old_registry and raw_manifest != old_manifest
    new_registry_row = next(row for row in json.loads(raw_registry)["entries"] if row["id"] == new_id)
    assert new_registry_row["owner"] == ["scripts/producer.py"]
    assert new_registry_row["layout_spec"] is None and new_registry_row["layout_spec_sha256"] is None
    manifest = json.loads(raw_manifest)
    assert manifest["registry"] == {"path": REGISTRY, "sha256": sha256(raw_registry), "bytes": len(raw_registry)}
    assert next(row for row in manifest["entries"] if row["schema_id"] == new_id) == {
        "schema_id": new_id, "layout_spec": None, "layout_spec_sha256": None, "layout_spec_bytes": None,
    }
    manifest_path.unlink()
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py", "--check"])
    assert registry_builder.main() == 0
    assert not manifest_path.exists()
    assert builder.main(["--check"], root=root) == 1
    assert "layout spec manifest drift — run scripts/build_schema_registry.py" in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py"])
    assert registry_builder.main() == 0
    assert (reg_path.read_bytes(), manifest_path.read_bytes()) == (raw_registry, raw_manifest)
    assert builder.main(["--check"], root=root) == 0


def test_unreadable_output_is_rejected_without_replacement(handoff, monkeypatch, capsys):
    root, _ = handoff
    assert builder.main([], root=root) == 0
    output = root / MANIFEST
    read = Path.read_bytes
    original = read(output)

    def read_bytes(path):
        if path == output:
            raise PermissionError("output is unreadable")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    assert builder.main(["--check"], root=root) == 1
    assert "output is unreadable" in capsys.readouterr().err
    assert read(output) == original


@pytest.mark.parametrize(("raw", "diagnostic"), [
    (b"", "expecting value"),
    (b'{"a":', "expecting value"),
    (b"\xff", "invalid start byte"),
    (b'{"x":1,"x":2}', "duplicate JSON object key"),
    (b'{"entries":[{"id":"a","id":"b"}]}', "duplicate JSON object key"),
    (b'{"x":NaN}', "non-finite"),
    (b'{"x":Infinity}', "non-finite"),
    (b'{"x":1e999}', "non-finite"),
])
def test_registry_parse_rejections_leave_output_untouched(handoff, capsys, raw, diagnostic):
    root, _ = handoff
    output = root / MANIFEST
    assert builder.main([], root=root) == 0
    before = output.read_bytes()
    (root / REGISTRY).write_bytes(raw)
    for args in ([], ["--check"]):
        assert builder.main(args, root=root) == 1
        assert diagnostic.lower() in capsys.readouterr().err.lower()
        assert output.read_bytes() == before


def test_decoder_recursion_failure_is_closed(handoff, monkeypatch, capsys):
    root, _ = handoff
    output = root / MANIFEST
    assert builder.main([], root=root) == 0
    before = output.read_bytes()

    def refuse(*args, **kwargs):
        raise RecursionError("decoder recursion limit")

    monkeypatch.setattr(builder.json, "loads", refuse)
    for args in ([], ["--check"]):
        assert builder.main(args, root=root) == 1
        assert "decoder recursion limit" in capsys.readouterr().err
        assert output.read_bytes() == before


@pytest.mark.parametrize(("field", "value", "diagnostic"), [
    ("unknown", None, "exactly the v0 entry keys"),
    ("id", ["mumei-demo.z/v0"], "invalid schema ID"),
    ("id", "mumei-demo.z/v0\n", "invalid schema ID"),
    ("id", MANIFEST_ID, "duplicate schema ID"),
    ("owner", [], "owner paths"),
    ("owner", ["scripts/a.py", "scripts/a.py"], "owner paths"),
    ("owner", ["../a.py"], "owner paths"),
    ("owner", [False], "owner paths"),
    ("status", ["active"], "invalid status"),
    ("status", "current", "invalid status"),
    ("registered_at_commit", "abc123", "registration commit SHA"),
    ("layout_spec", None, "pinned Markdown path"),
    ("layout_spec", "docs/../outside.md", "pinned Markdown path"),
    ("layout_spec", "docs//layout.md", "pinned Markdown path"),
    ("layout_spec", "/docs/layout.md", "pinned Markdown path"),
    ("layout_spec", "C:/docs/layout.md", "pinned Markdown path"),
    ("layout_spec", "docs\\layout.md", "pinned Markdown path"),
    ("layout_spec", "docs/layout\x00.md", "pinned Markdown path"),
    ("layout_spec", "docs/layout\n.md", "pinned Markdown path"),
    ("layout_spec", "docs/layout\ud800.md", "pinned Markdown path"),
    ("layout_spec", "schemas/registry.json", "pinned Markdown path"),
    ("layout_spec", "docs/layout.txt", "pinned Markdown path"),
    ("layout_spec_sha256", None, "lowercase SHA-256"),
    ("layout_spec_sha256", "A" * 64, "lowercase SHA-256"),
    ("layout_spec_sha256", True, "lowercase SHA-256"),
    ("layout_spec_sha256", "0" * 64, "layout spec digest mismatch"),
])
def test_registry_entry_rejections_do_not_create_manifest(handoff, capsys, field, value, diagnostic):
    root, registry = handoff
    registry["entries"][0][field] = value
    write_registry(root, registry)
    assert builder.main([], root=root) == 1
    assert diagnostic in capsys.readouterr().err
    assert not (root / MANIFEST).exists()


@pytest.mark.parametrize(("field", "value", "diagnostic"), [
    ("extra", None, "exactly the v0 top-level keys"),
    ("schema", "wrong/v0", "unexpected registry schema"),
    ("phase", " ", "nonblank string"),
    ("entries", [], "nonempty array"),
    ("entries", {}, "nonempty array"),
    ("entries", [None], "exactly the v0 entry keys"),
])
def test_registry_top_level_is_closed(handoff, capsys, field, value, diagnostic):
    root, registry = handoff
    registry[field] = value
    write_registry(root, registry)
    assert builder.main([], root=root) == 1
    assert diagnostic in capsys.readouterr().err
    assert not (root / MANIFEST).exists()


@pytest.mark.parametrize(("top_level", "field"), [(True, "phase"), (False, "layout_spec_sha256")])
def test_missing_registry_keys_are_rejected(handoff, capsys, top_level, field):
    root, registry = handoff
    record = registry if top_level else registry["entries"][0]
    del record[field]
    write_registry(root, registry)
    assert builder.main([], root=root) == 1
    assert "exactly the v0" in capsys.readouterr().err
    assert not (root / MANIFEST).exists()


@pytest.mark.parametrize("mutation", ["drop", "unpin", "repoint"])
def test_manifest_cannot_omit_or_repoint_its_own_spec(handoff, capsys, mutation):
    root, registry = handoff
    if mutation == "drop":
        registry["entries"].pop(1)
    elif mutation == "unpin":
        registry["entries"][1].update(layout_spec=None, layout_spec_sha256=None)
    else:
        registry["entries"][1] = registry_row(MANIFEST_ID, SHARED_SPEC, (root / SHARED_SPEC).read_bytes())
    write_registry(root, registry)
    assert builder.main([], root=root) == 1
    assert "manifest schema to its canonical layout spec" in capsys.readouterr().err
    assert not (root / MANIFEST).exists()


@pytest.mark.parametrize(("target", "kind"), [
    (REGISTRY, "missing"), (REGISTRY, "symlink"), (REGISTRY, "fifo"), (REGISTRY, "parent-symlink"),
    (SHARED_SPEC, "missing"), (SHARED_SPEC, "symlink"), (SHARED_SPEC, "fifo"),
    (SHARED_SPEC, "directory"), (SHARED_SPEC, "parent-symlink"),
    (MANIFEST, "symlink"), (MANIFEST, "fifo"), (MANIFEST, "directory"),
])
def test_unsafe_files_are_never_opened_or_replaced(handoff, tmp_path, monkeypatch, capsys, target, kind):
    root, _ = handoff
    assert builder.main([], root=root) == 0
    output = root / MANIFEST
    before = output.read_bytes()
    path = root / target
    data = path.read_bytes()
    victim = tmp_path / "outside"
    if kind == "parent-symlink":
        path.parent.rename(victim)
        path.parent.symlink_to(victim, target_is_directory=True)
    else:
        path.unlink()
        if kind == "symlink":
            victim.write_bytes(data)
            path.symlink_to(victim)
        elif kind == "fifo":
            os.mkfifo(path)
        elif kind == "directory":
            path.mkdir()
    read = Path.read_bytes

    def no_open(candidate):
        assert candidate != path, "unsafe file must be refused before reading"
        return read(candidate)

    monkeypatch.setattr(Path, "read_bytes", no_open)
    for args in ([], ["--check"]):
        assert builder.main(args, root=root) == 1
        diagnostic = capsys.readouterr().err
        if kind in {"fifo", "directory"}:
            expected = "non-file" if target == MANIFEST and not args else "not a regular file"
        else:
            expected = "missing" if kind == "missing" else "symlink"
        assert expected in diagnostic
    if target != MANIFEST:
        assert output.read_bytes() == before
    if kind == "symlink":
        assert path.is_symlink()
        assert victim.read_bytes() == data
    elif kind == "parent-symlink":
        assert path.parent.is_symlink()
        assert (victim / path.name).read_bytes() == data
    elif kind == "fifo":
        assert path.is_fifo()
    elif kind == "directory":
        assert path.is_dir()


def test_spec_byte_tamper_fails_even_with_current_manifest(handoff, capsys):
    root, _ = handoff
    assert builder.main([], root=root) == 0
    before = (root / MANIFEST).read_bytes()
    spec = root / SHARED_SPEC
    spec.write_bytes(spec.read_bytes() + b"\n")
    for args in ([], ["--check"]):
        assert builder.main(args, root=root) == 1
        assert "layout spec digest mismatch" in capsys.readouterr().err
        assert (root / MANIFEST).read_bytes() == before
