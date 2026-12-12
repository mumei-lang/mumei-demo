"""Tests for contract-benchmark pre-registration machinery.

Machinery-only coverage: no measurement execution, no LLM calls, no
positive-control target selection anywhere in this file. Every test that
validates a document runs against a hermetic git repository built in
tmp_path, because input-bytes closure is defined over committed bytes.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import contract_bench_preregistration as cb  # noqa: E402

CORPUS_SRC = ROOT / "tests/fixtures/contract-bench-prereg-corpus"
DIFF_SRC = ROOT / "tests/fixtures/contract-bench-prereg-corpus-intervention.diff"
SCRIPT = ROOT / "scripts/contract_bench_preregistration.py"


def git(repo: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )


def make_git_repo(tmp_path: Path) -> Path:
    """Hermetic measurement repo: corpus + intervention artifact committed."""
    repo = tmp_path / "repo"
    repo.mkdir()
    shutil.copytree(CORPUS_SRC, repo / "bench-corpus")
    (repo / "interventions").mkdir()
    shutil.copy(DIFF_SRC, repo / "interventions" / "treatment.diff")
    assert git(repo, "init", "-q").returncode == 0
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "commit.gpgsign", "false")
    assert git(repo, "add", "-A").returncode == 0
    assert git(repo, "commit", "-q", "-m", "seed").returncode == 0
    return repo


def repo_head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def make_template(repo: Path, **overrides):
    doc = cb.build_template(
        "test-measurement-1", repo / "bench-corpus", 10, ["baseline", "treatment"], repo_root=repo
    )
    for key, value in overrides.items():
        doc[key] = value
    return doc


def freeze_template(repo: Path, doc=None):
    doc = doc or make_template(repo)
    doc["state"] = "frozen"
    doc["created_at_utc"] = "2026-12-12T00:00:00Z"
    doc["hypothesis"]["statement"] = "treatment reduces malformed output rate"
    doc["hypothesis"]["primary_endpoint"] = "malformed_output rate difference"
    diff = repo / "interventions" / "treatment.diff"
    doc["arms"][1]["intervention"] = {
        "description": "pinned prompt diff",
        "artifact_relpath": "interventions/treatment.diff",
        "artifact_sha256": hashlib.sha256(diff.read_bytes()).hexdigest(),
    }
    doc["arms"][0]["intervention"]["description"] = "unmodified baseline prompts"
    doc["harness_pins"].update({
        "mumei_demo_commit": repo_head(repo),
        "mumei_version": "0.1.0",
        "verifier_binary_sha256": "b" * 64,
        "z3_version": "4.12.4",
        "model": "test-model",
        "endpoint": "https://example.invalid/v1",
        "temperature": 0.0,
    })
    doc["execution_rules"]["false_acceptance_definition"] = "buggy.outcome == 'proven'"
    return doc


def validate(doc, repo: Path):
    return cb.validate_preregistration(doc, repo)


def write_json(path: Path, obj) -> Path:
    path.write_bytes(cb.canonical_json(obj))
    return path


# ---------- cohort pinning ----------


def test_template_valid_against_committed_corpus(tmp_path):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo), repo) == []


def test_cohort_entries_sorted_unique(tmp_path):
    repo = make_git_repo(tmp_path)
    entries = cb.build_cohort(repo / "bench-corpus", repo)["corpus_entries"]
    paths = [entry["path"] for entry in entries]
    assert paths == sorted(paths) == sorted(set(paths))
    assert "nested/case-three.mm" in paths


def test_corpus_digest_deterministic(tmp_path):
    repo = make_git_repo(tmp_path)
    first = cb.build_cohort(repo / "bench-corpus", repo)["corpus_digest"]
    assert first == cb.build_cohort(repo / "bench-corpus", repo)["corpus_digest"]


def test_corpus_digest_is_content_hash(tmp_path):
    repo = make_git_repo(tmp_path)
    entries = cb.scan_corpus(repo / "bench-corpus")
    digest = cb.corpus_digest(entries)
    mutated = [dict(entry) for entry in entries]
    mutated[0]["sha256"] = "0" * 64
    assert cb.corpus_digest(mutated) != digest


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"][0].update(sha256="0" * 64), id="entry-digest"),
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"][0].update(bytes=0), id="entry-bytes"),
        pytest.param(lambda doc: doc["cohort"].update(corpus_digest="0" * 64), id="corpus-digest"),
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"].pop(0), id="entry-removal"),
        pytest.param(lambda doc: doc["cohort"].update(population_rule="pick later"), id="population-rule"),
        pytest.param(lambda doc: doc["cohort"].pop("corpus_relpath"), id="relpath-missing"),
    ],
)
def test_cohort_mutation_detected(tmp_path, mutate):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    mutate(doc)
    assert validate(doc, repo) != []


def test_unsorted_entries_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    entries = doc["cohort"]["corpus_entries"]
    entries.reverse()
    doc["cohort"]["corpus_digest"] = cb.corpus_digest(entries)
    problems = validate(doc, repo)
    assert any("sorted" in p for p in problems)


def test_live_corpus_drift_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    assert validate(doc, repo) == []
    target = repo / "bench-corpus" / "case-one.mm"
    target.write_text("mutated content\n")
    problems = validate(doc, repo)
    assert any("live corpus" in p or "uncommitted" in p for p in problems)


def test_live_corpus_new_file_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    (repo / "bench-corpus" / "extra.mm").write_text("added after pinning\n")
    assert validate(doc, repo) != []


def test_uncommitted_corpus_rejected_even_with_matching_bytes(tmp_path):
    """Blocking closure: byte-matching but uncommitted corpus files are not closed inputs."""
    repo = make_git_repo(tmp_path)
    # remove the corpus from git tracking but leave bytes in place
    assert git(repo, "rm", "-q", "-r", "--cached", "bench-corpus").returncode == 0
    assert git(repo, "commit", "-q", "-m", "untrack corpus").returncode == 0
    doc = make_template(repo)
    problems = validate(doc, repo)
    assert any("committed" in p or "uncommitted" in p or "ls-files" in p for p in problems)


def test_dirty_corpus_tree_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    (repo / "bench-corpus" / "case-one.mm").write_text(
        (repo / "bench-corpus" / "case-one.mm").read_text()
    )
    # touching mtime alone does not dirty; write real drift then restore bytes via git
    (repo / "bench-corpus" / "untracked.mm").write_text("x\n")
    problems = validate(doc, repo)
    assert problems != []


def test_corpus_outside_repo_rejected_at_build(tmp_path):
    repo = make_git_repo(tmp_path)
    outside = tmp_path / "outside"
    shutil.copytree(CORPUS_SRC, outside)
    with pytest.raises(ValueError, match="inside the repository|escapes the containment"):
        cb.build_cohort(outside, repo)


def test_corpus_relpath_pinned_in_template(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    assert doc["cohort"]["corpus_relpath"] == "bench-corpus"


@pytest.mark.parametrize("relpath", ["tests/fixtures", "tests/fixtures/corpus"])
def test_fixtures_prefix_banned(tmp_path, relpath):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["cohort"]["corpus_relpath"] = relpath
    problems = validate(doc, repo)
    assert any("fixture" in p for p in problems)


@pytest.mark.parametrize("bad_path", ["/abs/x.mm", "../up.mm", "a//b.mm", "a/./b.mm", "a\\b.mm"])
def test_unsafe_corpus_relpath_rejected(tmp_path, bad_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["cohort"]["corpus_entries"][0]["path"] = bad_path
    doc["cohort"]["corpus_digest"] = cb.corpus_digest(doc["cohort"]["corpus_entries"])
    problems = validate(doc, repo)
    assert any("unsafe relpath" in p or "sorted" in p for p in problems)


def test_symlink_in_corpus_rejected(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "real.mm").write_text("real\n")
    (corpus / "link.mm").symlink_to(corpus / "real.mm")
    with pytest.raises(ValueError, match="symlink"):
        cb.scan_corpus(corpus)


def test_symlinked_corpus_root_rejected(tmp_path):
    real = tmp_path / "real-corpus"
    shutil.copytree(CORPUS_SRC, real)
    link = tmp_path / "link-corpus"
    link.symlink_to(real)
    with pytest.raises(ValueError, match="symlink"):
        cb.scan_corpus(link)


def test_symlinked_intermediate_dir_rejected(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "real.mm").write_text("real\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "escaped.mm").write_text("escaped\n")
    (corpus / "sub").symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        cb.scan_corpus(corpus)


def test_empty_corpus_rejected(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="empty"):
        cb.scan_corpus(tmp_path / "empty")


# ---------- strict json ----------


def test_strict_loads_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="duplicate"):
        cb.strict_loads(b'{"a": 1, "a": 2}')


def test_strict_loads_rejects_non_finite():
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": NaN}')
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": Infinity}')


def test_strict_loads_rejects_negative_infinity_and_big_float():
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": -Infinity}')
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": 1e999}')


def test_strict_loads_accepts_tokens_inside_strings():
    doc = cb.strict_loads(b'{"note": "foo Infinity bar", "x": ["NaN"], "y": 1.5}')
    assert doc["note"] == "foo Infinity bar"
    assert doc["y"] == 1.5


# ---------- state machine ----------


def test_template_with_timestamp_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo, created_at_utc="2026-12-12T00:00:00Z"), repo) != []


def test_frozen_template_valid(tmp_path):
    repo = make_git_repo(tmp_path)
    assert validate(freeze_template(repo), repo) == []


@pytest.mark.parametrize(
    "bad_ts",
    ["2026-99-99T99:99:99Z", "2026-02-30T00:00:00Z", "2026-12-12T24:00:00Z", "not-a-date", "2026-12-12 00:00:00"],
)
def test_frozen_impossible_timestamp_rejected(tmp_path, bad_ts):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["created_at_utc"] = bad_ts
    assert validate(doc, repo) != []


@pytest.mark.parametrize("field", ["statement", "primary_endpoint"])
def test_frozen_hypothesis_required(tmp_path, field):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["hypothesis"][field] = ""
    assert validate(doc, repo) != []


def test_template_state_allows_empty_hypothesis(tmp_path):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo), repo) == []


# ---------- arms ----------


def test_single_arm_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = cb.build_template("test-measurement-1", repo / "bench-corpus", 10, ["baseline"], repo_root=repo)
    assert validate(doc, repo) != []


def test_duplicate_arm_ids_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = cb.build_template("test-measurement-1", repo / "bench-corpus", 10, ["a", "a"], repo_root=repo)
    assert validate(doc, repo) != []


def test_non_string_arm_id_rejected_without_crash(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["arms"][0]["arm_id"] = ["unhashable"]
    assert validate(doc, repo) != []
    doc = make_template(repo)
    doc["arms"][0]["arm_id"] = 7
    assert validate(doc, repo) != []


@pytest.mark.parametrize("bad_id", ["X", "has space", "a/b", "", "x"])
def test_measurement_id_format(tmp_path, bad_id):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo, measurement_id=bad_id), repo) != []


@pytest.mark.parametrize("ok_id", ["round4-intervention-a", "cohort.measurement.v2", "abc"])
def test_measurement_id_format_valid(tmp_path, ok_id):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo, measurement_id=ok_id), repo) == []


def test_two_control_arms_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["arms"][1]["role"] = "control"
    assert validate(doc, repo) != []


def test_no_control_arm_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["arms"][0]["role"] = "treatment"
    assert validate(doc, repo) != []


def test_relpath_without_digest_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["arms"][1]["intervention"]["artifact_relpath"] = "x.diff"
    assert validate(doc, repo) != []


def test_digest_without_relpath_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    doc["arms"][1]["intervention"]["artifact_sha256"] = "0" * 64
    assert validate(doc, repo) != []


def test_arm_artifact_digest_mismatch_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["arms"][1]["intervention"]["artifact_sha256"] = "0" * 64
    problems = validate(doc, repo)
    assert any("digest mismatch" in p for p in problems)


def test_arm_artifact_missing_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["arms"][1]["intervention"]["artifact_relpath"] = "interventions/absent.diff"
    assert validate(doc, repo) != []


def test_arm_artifact_symlink_component_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    outside = tmp_path / "outside.diff"
    outside.write_text("escaped\n")
    linkdir = repo / "linked"
    linkdir.symlink_to(tmp_path)
    doc = freeze_template(repo)
    doc["arms"][1]["intervention"]["artifact_relpath"] = "linked/outside.diff"
    doc["arms"][1]["intervention"]["artifact_sha256"] = hashlib.sha256(outside.read_bytes()).hexdigest()
    problems = validate(doc, repo)
    assert any("symlink" in p for p in problems)


def test_frozen_treatment_arm_requires_artifact(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["arms"][1]["intervention"] = {"description": "desc", "artifact_relpath": None, "artifact_sha256": None}
    assert validate(doc, repo) != []


def test_template_allows_null_intervention(tmp_path):
    repo = make_git_repo(tmp_path)
    assert validate(make_template(repo), repo) == []


# ---------- harness pins ----------


def test_frozen_requires_all_harness_fields(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    for field in ("mumei_version", "z3_version", "model", "endpoint"):
        doc["harness_pins"][field] = ""
    assert validate(doc, repo) != []


def test_fake_commit_rejected(tmp_path):
    """Blocking regression: a hex40 that is not a real commit fails closed."""
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["mumei_demo_commit"] = "a" * 40
    problems = validate(doc, repo)
    assert any("not a commit" in p for p in problems)


def test_non_ancestor_commit_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    other = tmp_path / "other"
    shutil.copytree(repo, other, ignore=shutil.ignore_patterns(".git"))
    other.mkdir(exist_ok=True)
    # build an independent repo with its own history
    independent = tmp_path / "independent"
    independent.mkdir()
    (independent / "x").write_text("x\n")
    git(independent, "init", "-q")
    git(independent, "config", "user.email", "t@e.invalid")
    git(independent, "config", "user.name", "T")
    git(independent, "config", "commit.gpgsign", "false")
    git(independent, "add", "-A")
    git(independent, "commit", "-q", "-m", "independent")
    foreign_head = git(independent, "rev-parse", "HEAD").stdout.strip()
    doc = freeze_template(repo)
    doc["harness_pins"]["mumei_demo_commit"] = foreign_head
    problems = validate(doc, repo)
    assert any("not a commit" in p or "not an ancestor" in p for p in problems)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://user:pass@example.invalid/v1",
        "https://user@example.invalid/v1",
        "https://example.invalid/v1?api_key=secret",
        "https://example.invalid/v1#fragment",
        "example.invalid/v1",
        "",
    ],
)
def test_endpoint_credential_or_malformed_rejected(tmp_path, endpoint):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["endpoint"] = endpoint
    assert validate(doc, repo) != []


@pytest.mark.parametrize("endpoint", ["https://example.invalid/v1", "https://api.openai.com/v1/chat/completions"])
def test_endpoint_plain_absolute_accepted(tmp_path, endpoint):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["endpoint"] = endpoint
    assert validate(doc, repo) == []


@pytest.mark.parametrize("temperature", [-0.1, 2.1, "0", True, None])
def test_temperature_range_enforced(tmp_path, temperature):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["temperature"] = temperature
    assert validate(doc, repo) != []


def test_api_key_presence_rule_exact(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["api_key_presence_rule"] = "the key value is recorded"
    assert validate(doc, repo) != []


# ---------- execution rules ----------


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda e: e.update(operational_failure_states=[]), id="ops-empty"),
        pytest.param(lambda e: e.update(measurement_outcome_states=[]), id="outcome-empty"),
        pytest.param(lambda e: e.update(whole_round_retry_max=2), id="retry-over-ceiling"),
        pytest.param(lambda e: e.update(whole_round_retry_max=-1), id="retry-negative"),
        pytest.param(lambda e: e.update(second_failure_terminal_state="refuted"), id="terminal-state"),
        pytest.param(lambda e: e.update(reclassification_prohibited=False), id="reclassification"),
        pytest.param(lambda e: e.update(outcome_extension_prohibited=False), id="extension"),
        pytest.param(lambda e: e.update(rounds=0), id="rounds-zero"),
        pytest.param(lambda e: e.update(rounds=1001), id="rounds-huge"),
        pytest.param(lambda e: e.update(interleaving=""), id="interleaving-empty"),
    ],
)
def test_execution_rule_mutations_detected(tmp_path, mutate):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    mutate(doc["execution_rules"])
    assert validate(doc, repo) != []


def test_retry_ceiling_zero_and_one_accepted(tmp_path):
    repo = make_git_repo(tmp_path)
    for retry in (0, 1):
        doc = freeze_template(repo)
        doc["execution_rules"]["whole_round_retry_max"] = retry
        assert validate(doc, repo) == []


# ---------- boundary / closure / amendment rules ----------


@pytest.mark.parametrize(
    "section,field,value",
    [
        ("artifact_closure", "vendoring_rule", "artifacts may be regenerated"),
        ("artifact_closure", "preflight_required", False),
        ("artifact_closure", "digest_pin_table_required", False),
        ("artifact_closure", "pin_fields", ["path"]),
        ("artifact_closure", "capture_state_attribution_required", False),
        ("boundary", "provider_determinism_assumed", True),
        ("boundary", "human_adjudication_rule", "machine output substitutes"),
        ("amendment_rules", "pre_execution_only", False),
        ("amendment_rules", "outcome_independence_required", False),
        ("amendment_rules", "frozen_bytes_immutable", False),
    ],
)
def test_exact_text_sections_enforced(tmp_path, section, field, value):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc[section][field] = value
    assert validate(doc, repo) != []


def test_non_promotion_statement_dropped_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["boundary"]["non_promotion_statements"] = doc["boundary"]["non_promotion_statements"][:-1]
    assert validate(doc, repo) != []


def test_void_rules_mutation_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["void_rules"] = []
    assert validate(doc, repo) != []


def test_extra_top_key_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["extra"] = 1
    assert validate(doc, repo) != []


def test_missing_top_key_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    del doc["cohort"]
    assert validate(doc, repo) != []


# ---------- freeze transition machinery ----------


def make_freezable_template(repo: Path):
    """Template with all meaning-bearing fields pre-filled, ready for freeze."""
    doc = make_template(repo)
    doc["hypothesis"]["statement"] = "treatment reduces malformed output rate"
    doc["hypothesis"]["primary_endpoint"] = "malformed_output rate difference"
    doc["arms"][0]["intervention"]["description"] = "unmodified baseline prompts"
    doc["arms"][1]["intervention"]["description"] = "pinned prompt diff"
    doc["arms"][1]["intervention"]["artifact_relpath"] = "interventions/treatment.diff"
    doc["execution_rules"]["false_acceptance_definition"] = "buggy.outcome == 'proven'"
    return doc


def make_verifier_binary(tmp_path: Path) -> Path:
    binary = tmp_path / "verifier.bin"
    binary.write_bytes(b"fake verifier bytes for digest pinning")
    return binary


def freeze_doc(repo: Path, tmp_path: Path, template=None):
    template = template or make_freezable_template(repo)
    frozen, problems = cb.freeze_transition(
        template, repo, "prereg.json",
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        make_verifier_binary(tmp_path),
    )
    assert problems == [], problems
    return frozen


def test_freeze_transition_produces_valid_frozen_document(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    assert frozen["state"] == "frozen"
    assert frozen["harness_pins"]["mumei_demo_commit"] == repo_head(repo)
    assert frozen["harness_pins"]["verifier_binary_sha256"] == hashlib.sha256(
        make_verifier_binary(tmp_path).read_bytes()
    ).hexdigest()
    assert validate(frozen, repo) == []


def test_freeze_fills_intervention_digest_mechanically(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    diff = repo / "interventions" / "treatment.diff"
    assert frozen["arms"][1]["intervention"]["artifact_sha256"] == hashlib.sha256(diff.read_bytes()).hexdigest()


def test_freeze_refuses_dirty_tree(tmp_path):
    repo = make_git_repo(tmp_path)
    (repo / "unrelated.txt").write_text("dirty\n")
    template = make_freezable_template(repo)
    _, problems = cb.freeze_transition(
        template, repo, "prereg.json",
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        make_verifier_binary(tmp_path),
    )
    assert any("dirty" in p for p in problems)


def test_freeze_allows_document_path_itself_dirty(tmp_path):
    repo = make_git_repo(tmp_path)
    # the pre-reg document being written is the only tolerated dirty path
    template = make_freezable_template(repo)
    frozen, problems = cb.freeze_transition(
        template, repo, "prereg.json",
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        make_verifier_binary(tmp_path),
    )
    assert problems == []


def test_freeze_refuses_non_template_input(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    template["state"] = "frozen"
    _, problems = cb.freeze_transition(
        template, repo, None,
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        make_verifier_binary(tmp_path),
    )
    assert any("template" in p for p in problems)


def test_freeze_refuses_missing_verifier_binary(tmp_path):
    repo = make_git_repo(tmp_path)
    _, problems = cb.freeze_transition(
        make_freezable_template(repo), repo, None,
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        tmp_path / "absent.bin",
    )
    assert any("verifier binary" in p for p in problems)


def test_freeze_self_sealing_rejects_unfreezable_template(tmp_path):
    """A template missing meaning-bearing fields cannot freeze — self-sealing catches it."""
    repo = make_git_repo(tmp_path)
    template = make_template(repo)  # hypothesis/false_acceptance empty
    _, problems = cb.freeze_transition(
        template, repo, None,
        "0.1.0", "4.12.4", "test-model", "https://example.invalid/v1", 0.0,
        make_verifier_binary(tmp_path),
    )
    assert any("self-sealing" in p for p in problems)


def test_freeze_receipt_roundtrip(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt = cb.build_freeze_receipt(frozen_bytes, frozen["cohort"]["corpus_digest"], SCRIPT)
    receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
    assert cb.validate_freeze_receipt(receipt, frozen_bytes, SCRIPT) == []


def test_freeze_receipt_doc_digest_mutation_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt = cb.build_freeze_receipt(frozen_bytes, frozen["cohort"]["corpus_digest"], SCRIPT)
    receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
    receipt["frozen_doc_sha256"] = "0" * 64
    assert cb.validate_freeze_receipt(receipt, frozen_bytes, SCRIPT) != []


def test_freeze_receipt_key_exactness(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt = cb.build_freeze_receipt(frozen_bytes, frozen["cohort"]["corpus_digest"], SCRIPT)
    receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
    receipt["extra"] = 1
    assert cb.validate_freeze_receipt(receipt, frozen_bytes, SCRIPT) != []


# ---------- amendment chain machinery ----------


def make_amendment(index, parent_digest, effective_doc, fields, timestamp="2099-01-01T01:00:00Z"):
    effective_bytes = cb.canonical_json(effective_doc)
    return {
        "schema": cb.AMENDMENT_SCHEMA,
        "amendment_index": index,
        "parent_chain_sha256": parent_digest,
        "amended_at_utc": timestamp,
        "amended_fields": fields,
        "rationale": "structural correction observed before any execution",
        "outcome_independence_statement": cb.OUTCOME_INDEPENDENCE_STATEMENT,
        "amended_document_sha256": hashlib.sha256(effective_bytes).hexdigest(),
    }


def amend_field(frozen, path_fields: dict):
    """Return (effective_doc, flat_field_paths) applying dotted-path mutations."""
    effective = json.loads(json.dumps(frozen))
    for dotted, value in path_fields.items():
        parts = dotted.split(".")
        target = effective
        for part in parts[:-1]:
            target = target[part]
        target[parts[-1]] = value
    return effective


def make_chain(repo: Path, tmp_path: Path):
    """A valid frozen doc + one-amendment chain; returns (frozen_bytes, entries)."""
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    effective = amend_field(frozen, {"harness_pins.model": "test-model-v2"})
    diff = cb.json_diff_paths(frozen, effective)
    amendment = make_amendment(0, cb.frozen_document_digest(frozen_bytes), effective, sorted(diff))
    amendment_bytes = cb.canonical_json(amendment)
    return frozen_bytes, [(amendment, amendment_bytes, effective)]


def test_valid_chain_accepted(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    assert cb.verify_amendment_chain(frozen_bytes, entries, repo) == []


def test_empty_chain_accepted(tmp_path):
    """A frozen document without amendments is a valid degenerate chain."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    assert cb.verify_amendment_chain(cb.canonical_json(frozen), [], repo) == []


def test_chain_broken_digest_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    broken = dict(amendment, parent_chain_sha256="0" * 64)
    entries = [(broken, cb.canonical_json(broken), effective)]
    problems = cb.verify_amendment_chain(frozen_bytes, entries, repo)
    assert any("parent_chain_sha256" in p for p in problems)


def test_chain_index_jump_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    jumped = dict(amendment, amendment_index=5)
    problems = cb.verify_amendment_chain(frozen_bytes, [(jumped, cb.canonical_json(jumped), effective)], repo)
    assert any("amendment_index" in p for p in problems)


def test_chain_undeclared_field_diff_detected(tmp_path):
    """The exact-diff check: amending a field not enumerated in amended_fields fails."""
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    narrowed = dict(amendment, amended_fields=[])
    # amended_fields empty is itself invalid, use wrong non-empty enumeration
    narrowed["amended_fields"] = ["harness_pins.z3_version"]
    problems = cb.verify_amendment_chain(frozen_bytes, [(narrowed, cb.canonical_json(narrowed), effective)], repo)
    assert any("do not match the actual document diff" in p for p in problems)


def test_chain_amended_document_digest_mismatch_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    wrong = dict(amendment, amended_document_sha256="0" * 64)
    problems = cb.verify_amendment_chain(frozen_bytes, [(wrong, cb.canonical_json(wrong), effective)], repo)
    assert any("amended_document_sha256" in p for p in problems)


def test_chain_post_freeze_edit_of_frozen_bytes_detected(tmp_path):
    """Frozen bytes immutability: editing the frozen doc invalidates the chain tip."""
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    frozen_doc = cb.strict_loads(frozen_bytes)
    frozen_doc["hypothesis"]["statement"] = "edited after freeze"
    edited_bytes = cb.canonical_json(frozen_doc)
    problems = cb.verify_amendment_chain(edited_bytes, entries, repo)
    assert any("parent_chain_sha256" in p for p in problems)


def test_chain_timestamp_regression_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    eff1 = amend_field(frozen, {"harness_pins.model": "m2"})
    eff2 = amend_field(eff1, {"harness_pins.z3_version": "4.13.0"})
    a1 = make_amendment(0, cb.frozen_document_digest(frozen_bytes), eff1, sorted(cb.json_diff_paths(frozen, eff1)), "2099-01-01T02:00:00Z")
    a1_bytes = cb.canonical_json(a1)
    a2 = make_amendment(1, hashlib.sha256(a1_bytes).hexdigest(), eff2, sorted(cb.json_diff_paths(eff1, eff2)), "2099-01-01T01:00:00Z")
    entries = [(a1, a1_bytes, eff1), (a2, cb.canonical_json(a2), eff2)]
    problems = cb.verify_amendment_chain(frozen_bytes, entries, repo)
    assert any("monotonically" in p for p in problems)


def test_two_amendment_valid_chain_accepted(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    eff1 = amend_field(frozen, {"harness_pins.model": "m2"})
    eff2 = amend_field(eff1, {"harness_pins.z3_version": "4.13.0"})
    a1 = make_amendment(0, cb.frozen_document_digest(frozen_bytes), eff1, sorted(cb.json_diff_paths(frozen, eff1)), "2099-01-01T01:00:00Z")
    a1_bytes = cb.canonical_json(a1)
    a2 = make_amendment(1, hashlib.sha256(a1_bytes).hexdigest(), eff2, sorted(cb.json_diff_paths(eff1, eff2)), "2099-01-01T02:00:00Z")
    entries = [(a1, a1_bytes, eff1), (a2, cb.canonical_json(a2), eff2)]
    assert cb.verify_amendment_chain(frozen_bytes, entries, repo) == []


@pytest.mark.parametrize("token", ["proven", "refuted", "malformed_output", "solver_timeout", "runner_exit_nonzero"])
def test_amendment_outcome_vocabulary_rejected(tmp_path, token):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    tainted = dict(amendment, rationale=f"adjusted because round looked {token}")
    problems = cb.verify_amendment_chain(frozen_bytes, [(tainted, cb.canonical_json(tainted), effective)], repo)
    assert any("vocabulary" in p for p in problems)


def test_amendment_exact_statement_required(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    wrong = dict(amendment, outcome_independence_statement="we did not look at outcomes, promise")
    problems = cb.verify_amendment_chain(frozen_bytes, [(wrong, cb.canonical_json(wrong), effective)], repo)
    assert any("exact text" in p for p in problems)


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda a: a.update(amended_at_utc="2026-99-99T99:99:99Z"), id="impossible-timestamp"),
        pytest.param(lambda a: a.update(rationale=""), id="empty-rationale"),
        pytest.param(lambda a: a.update(rationale="   "), id="blank-rationale"),
        pytest.param(lambda a: a.update(amended_fields=["x", "x"]), id="duplicate-fields"),
        pytest.param(lambda a: a.update(schema="wrong/v1"), id="schema"),
        pytest.param(lambda a: a.pop("amended_fields"), id="missing-key"),
        pytest.param(lambda a: a.update(extra=1), id="extra-key"),
    ],
)
def test_amendment_shape_mutations_detected(tmp_path, mutate):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    amendment, _, effective = entries[0]
    mutated = dict(amendment)
    mutate(mutated)
    problems = cb.verify_amendment_chain(frozen_bytes, [(mutated, cb.canonical_json(mutated), effective)], repo)
    assert problems != []


def test_chain_rejects_non_frozen_input(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = make_template(repo)
    problems = cb.verify_amendment_chain(cb.canonical_json(doc), [], repo)
    assert any("frozen" in p for p in problems)


# ---------- execution binding machinery ----------


def make_receipt_bytes(repo: Path, frozen_bytes: bytes) -> bytes:
    """Receipt bytes consistent with the frozen document, as the freeze CLI would issue."""
    frozen = json.loads(frozen_bytes)
    receipt = cb.build_freeze_receipt(
        frozen_bytes, frozen["cohort"]["corpus_digest"], Path(cb.__file__).resolve()
    )
    receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
    return cb.canonical_json(receipt)


def make_binding(repo: Path, tmp_path: Path):
    frozen_bytes, entries = make_chain(repo, tmp_path)
    receipt_bytes = make_receipt_bytes(repo, frozen_bytes)
    binding = {
        "schema": cb.EXECUTION_BINDING_SCHEMA,
        "frozen_doc_sha256": cb.frozen_document_digest(frozen_bytes),
        "amendment_chain_digests": [hashlib.sha256(a_bytes).hexdigest() for _, a_bytes, _ in entries],
        "execution_start_utc": "2099-01-01T03:00:00Z",
        "evidence_commit": repo_head(repo),
        "freeze_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
    }
    pair_entries = [(doc, raw) for doc, raw, _ in entries]
    effective_bytes_list = [cb.canonical_json(effective) for _, _, effective in entries]
    return binding, frozen_bytes, pair_entries, receipt_bytes, effective_bytes_list


def test_valid_execution_binding_accepted(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    assert cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes) == []


def test_binding_frozen_digest_rehash_mismatch_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    binding["frozen_doc_sha256"] = "0" * 64
    problems = cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes)
    assert any("frozen_doc_sha256" in p for p in problems)


def test_binding_chain_digest_dropped_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    binding["amendment_chain_digests"] = []
    problems = cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes)
    assert any("length" in p for p in problems)


def test_binding_chain_digest_reordered_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    eff1 = amend_field(frozen, {"harness_pins.model": "m2"})
    eff2 = amend_field(eff1, {"harness_pins.z3_version": "4.13.0"})
    a1 = make_amendment(0, cb.frozen_document_digest(frozen_bytes), eff1, sorted(cb.json_diff_paths(frozen, eff1)), "2099-01-01T01:00:00Z")
    a1_bytes = cb.canonical_json(a1)
    a2 = make_amendment(1, hashlib.sha256(a1_bytes).hexdigest(), eff2, sorted(cb.json_diff_paths(eff1, eff2)), "2099-01-01T02:00:00Z")
    a2_bytes = cb.canonical_json(a2)
    binding = {
        "schema": cb.EXECUTION_BINDING_SCHEMA,
        "frozen_doc_sha256": cb.frozen_document_digest(frozen_bytes),
        "amendment_chain_digests": [hashlib.sha256(a2_bytes).hexdigest(), hashlib.sha256(a1_bytes).hexdigest()],
        "execution_start_utc": "2099-01-01T03:00:00Z",
        "evidence_commit": repo_head(repo),
        "freeze_receipt_sha256": hashlib.sha256(make_receipt_bytes(repo, frozen_bytes)).hexdigest(),
    }
    problems = cb.execution_binding_problems(binding, frozen_bytes, [(a1, a1_bytes), (a2, a2_bytes)], repo)
    assert any("does not match the amendment file bytes" in p for p in problems)


def test_binding_execution_before_amendment_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    binding["execution_start_utc"] = "2099-01-01T00:30:00Z"  # before amendment at 01:00
    problems = cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes)
    assert any("not before execution_start" in p for p in problems)


def test_binding_fake_evidence_commit_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    binding["evidence_commit"] = "a" * 40
    problems = cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes)
    assert any("not a commit" in p for p in problems)


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda b: b.pop("evidence_commit"), id="missing-key"),
        pytest.param(lambda b: b.update(extra=1), id="extra-key"),
        pytest.param(lambda b: b.update(schema="wrong/v1"), id="schema"),
        pytest.param(lambda b: b.update(execution_start_utc="2026-99-99T99:99:99Z"), id="impossible-timestamp"),
    ],
)
def test_binding_shape_mutations_detected(tmp_path, mutate):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    mutate(binding)
    assert cb.execution_binding_problems(binding, frozen_bytes, entries, repo, receipt_bytes=receipt_bytes) != []


# ---------- json diff machinery ----------


def test_json_diff_paths_exact():
    before = {"a": {"b": 1, "c": [1, 2]}, "d": "x"}
    after = {"a": {"b": 1, "c": [1, 3]}, "d": "x"}
    assert cb.json_diff_paths(before, after) == {"a.c[1]"}


def test_json_diff_paths_detects_addition_and_removal():
    before = {"a": 1}
    after = {"a": 1, "b": 2}
    assert cb.json_diff_paths(before, after) == {"b"}
    assert cb.json_diff_paths(after, before) == {"b"}


# ---------- CLI ----------


def run_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )


def test_cli_validate_valid_document(tmp_path):
    repo = make_git_repo(tmp_path)
    doc_path = write_json(tmp_path / "doc.json", freeze_template(repo))
    result = run_cli("validate", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 0, result.stderr
    assert '"outcome": "valid"' in result.stdout


def test_cli_validate_invalid_document_exit_1(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["endpoint"] = "https://user:pass@example.invalid/"
    doc_path = write_json(tmp_path / "doc.json", doc)
    result = run_cli("validate", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 1
    assert "userinfo" in result.stdout


def test_cli_validate_strict_json_rejection(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"a": 1, "a": 2}')
    result = run_cli("validate", "--input", str(bad), "--repo-root", str(tmp_path))
    assert result.returncode == 1
    assert "strict json" in result.stdout


def test_cli_validate_non_finite_rejection(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"a": 1e999}')
    result = run_cli("validate", "--input", str(bad), "--repo-root", str(tmp_path))
    assert result.returncode == 1


def test_cli_verify_frozen_emits_digest(tmp_path):
    repo = make_git_repo(tmp_path)
    doc_path = write_json(tmp_path / "doc.json", freeze_template(repo))
    result = run_cli("verify-frozen", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    assert payload["frozen_document_digest"] == hashlib.sha256(doc_path.read_bytes()).hexdigest()


def test_cli_verify_frozen_rejects_template(tmp_path):
    repo = make_git_repo(tmp_path)
    doc_path = write_json(tmp_path / "doc.json", make_template(repo))
    result = run_cli("verify-frozen", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 1


def test_cli_freeze_end_to_end(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    output = repo / "prereg.json"
    receipt_out = repo / "prereg.receipt.json"
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(output),
        "--receipt-output", str(receipt_out),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    frozen = cb.strict_load(output)
    assert validate(frozen, repo) == []
    receipt = cb.strict_load(receipt_out)
    assert cb.validate_freeze_receipt(receipt, output.read_bytes(), SCRIPT) == []


def test_cli_freeze_refuses_overwrite(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    output = repo / "prereg.json"
    output.write_text("pre-existing")
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(output),
        "--receipt-output", str(repo / "prereg.receipt.json"),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert output.read_text() == "pre-existing"


def test_cli_freeze_dirty_tree_refusal(tmp_path):
    repo = make_git_repo(tmp_path)
    (repo / "dirty.txt").write_text("dirty\n")
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(repo / "prereg.json"),
        "--receipt-output", str(repo / "prereg.receipt.json"),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "dirty" in result.stdout


def test_cli_verify_chain_end_to_end(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    frozen_path = tmp_path / "frozen.json"
    frozen_path.write_bytes(frozen_bytes)
    amendment, amendment_bytes, effective = entries[0]
    amendment_path = write_json(tmp_path / "amendment-0.json", amendment)
    # note: amendment file bytes must be exactly what chain digests cover
    amendment_path.write_bytes(amendment_bytes)
    effective_path = write_json(tmp_path / "effective-0.json", effective)
    result = run_cli(
        "verify-chain", "--input", str(frozen_path),
        "--amendments", str(amendment_path),
        "--effective-docs", str(effective_path),
        "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_cli_verify_chain_broken_exit_1(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    frozen_path = tmp_path / "frozen.json"
    frozen_path.write_bytes(frozen_bytes)
    amendment, _, effective = entries[0]
    broken = dict(amendment, parent_chain_sha256="0" * 64)
    amendment_path = tmp_path / "amendment-0.json"
    amendment_path.write_bytes(cb.canonical_json(broken))
    effective_path = write_json(tmp_path / "effective-0.json", effective)
    result = run_cli(
        "verify-chain", "--input", str(frozen_path),
        "--amendments", str(amendment_path),
        "--effective-docs", str(effective_path),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1


def test_cli_verify_binding_end_to_end(tmp_path):
    """CLI smoke: the full verify-binding flow over committed in-repo artifacts.

    Protocol artifacts outside the repository root fail closed by design (the
    evidence commit tree cannot bind them), so the happy path uses committed
    in-repo artifacts.
    """
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_cli_verify_binding_mismatch_exit_1(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    binding["frozen_doc_sha256"] = "0" * 64
    binding_path = write_json(tmp_path / "binding.json", binding)
    frozen_path = tmp_path / "frozen.json"
    frozen_path.write_bytes(frozen_bytes)
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_bytes(receipt_bytes)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1


def test_cli_build_template_roundtrip(tmp_path):
    repo = make_git_repo(tmp_path)
    result = run_cli(
        "build-template", "--measurement-id", "test-measurement-1",
        "--corpus-dir", str(repo / "bench-corpus"), "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stderr
    doc = json.loads(result.stdout)
    assert doc["state"] == "template"
    assert validate(doc, repo) == []


def test_non_fixed_point_check_detects_document_in_base_commit(tmp_path):
    """The base commit must not already contain the pre-reg document path."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_template(repo)
    # commit the document into the repo, then pin THAT commit as base
    doc_path = repo / "prereg.json"
    doc_path.write_bytes(cb.canonical_json(frozen))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add prereg")
    frozen["harness_pins"]["mumei_demo_commit"] = repo_head(repo)
    doc_path.write_bytes(cb.canonical_json(frozen))
    problems = cb._document_base_commit_problems(frozen, doc_path, repo)
    assert any("already contains" in p for p in problems)


def test_non_fixed_point_check_passes_for_true_base(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_template(repo)
    doc_path = repo / "prereg.json"
    doc_path.write_bytes(cb.canonical_json(frozen))
    assert cb._document_base_commit_problems(frozen, doc_path, repo) == []


def test_canonical_json_deterministic(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    assert cb.canonical_json(doc) == cb.canonical_json(doc)
    assert cb.canonical_json({"b": 1, "a": 2}) == cb.canonical_json({"a": 2, "b": 1})


# ---------- blocking regression additions (round 2) ----------


def test_endpoint_unparseable_url_rejected_not_crash(tmp_path):
    """Blocking repro: http://[::1 crashed urlsplit; must be a fail-closed problem."""
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    doc["harness_pins"]["endpoint"] = "http://[::1"
    problems = validate(doc, repo)
    assert any("malformed URL" in p or "endpoint" in p for p in problems)


def test_verify_chain_requires_effective_docs_when_amendments_present(tmp_path):
    """Blocking repro: amendments without effective docs must not pass vacuously."""
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    frozen_path = tmp_path / "frozen.json"
    frozen_path.write_bytes(frozen_bytes)
    amendment, amendment_bytes, _effective = entries[0]
    amendment_path = tmp_path / "amendment-0.json"
    amendment_path.write_bytes(amendment_bytes)
    result = run_cli(
        "verify-chain", "--input", str(frozen_path),
        "--amendments", str(amendment_path),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "effective" in result.stdout


def test_verify_binding_rejects_wrong_schema_frozen_document(tmp_path):
    """Blocking repro: binding digest match must not rescue an invalid frozen doc."""
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    frozen_doc = cb.strict_loads(frozen_bytes)
    frozen_doc["schema"] = "wrong-schema"
    corrupted = cb.canonical_json(frozen_doc)
    binding["frozen_doc_sha256"] = hashlib.sha256(corrupted).hexdigest()
    # chain linkage from the corrupted digest would break too; drop amendments for isolation
    binding["amendment_chain_digests"] = []
    problems = cb.execution_binding_problems(binding, corrupted, [], repo)
    assert any("frozen document" in p for p in problems)


def test_verify_binding_rejects_unrelated_amendment_chain(tmp_path):
    """Blocking repro: unrelated amendment files must not pass binding verification."""
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    amendment_doc, amendment_bytes = entries[0]
    unrelated = dict(amendment_doc, parent_chain_sha256="0" * 64)
    unrelated_bytes = cb.canonical_json(unrelated)
    binding["amendment_chain_digests"] = [hashlib.sha256(unrelated_bytes).hexdigest()]
    problems = cb.execution_binding_problems(binding, frozen_bytes, [(unrelated, unrelated_bytes)], repo)
    assert any("does not continue the chain" in p for p in problems)


def test_intervention_uncommitted_bytes_rejected(tmp_path):
    """Blocking repro: intervention artifact must be committed, not just byte-matching."""
    repo = make_git_repo(tmp_path)
    assert git(repo, "rm", "-q", "--cached", "interventions/treatment.diff").returncode == 0
    assert git(repo, "commit", "-q", "-m", "untrack intervention").returncode == 0
    doc = freeze_template(repo)
    doc["harness_pins"]["mumei_demo_commit"] = repo_head(repo)
    problems = validate(doc, repo)
    assert any("not committed" in p for p in problems)


def test_intervention_dirty_bytes_rejected(tmp_path):
    repo = make_git_repo(tmp_path)
    doc = freeze_template(repo)
    target = repo / "interventions" / "treatment.diff"
    original = target.read_bytes()
    target.write_bytes(original + b"\nextra")
    # digest still pins original bytes — mutation makes both digest mismatch AND dirty;
    # restore bytes but keep dirty via a second file change then revert content:
    target.write_bytes(original)
    (repo / "interventions" / "treatment.diff").write_bytes(original + b" ")
    problems = validate(doc, repo)
    assert problems != []


def test_scan_corpus_parent_symlink_escape_rejected(tmp_path):
    """Blocking repro: repo/linkparent -> tmp must not expose outside bytes to the scan."""
    repo = make_git_repo(tmp_path)
    outside = tmp_path / "outside-corpus"
    shutil.copytree(CORPUS_SRC, outside)
    linkparent = repo / "linkparent"
    linkparent.symlink_to(tmp_path)
    with pytest.raises(ValueError, match="symlink|escapes"):
        cb.scan_corpus(linkparent / "outside-corpus", containment_root=repo)


def test_scan_corpus_containment_positive_control(tmp_path):
    repo = make_git_repo(tmp_path)
    entries = cb.scan_corpus(repo / "bench-corpus", containment_root=repo)
    assert len(entries) >= 3


def test_verify_frozen_runs_non_fixed_point_check(tmp_path):
    """Blocking repro: verify-frozen must run the non-fixed-point check too."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_template(repo)
    doc_path = repo / "prereg.json"
    doc_path.write_bytes(cb.canonical_json(frozen))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add prereg")
    frozen["harness_pins"]["mumei_demo_commit"] = repo_head(repo)
    doc_path.write_bytes(cb.canonical_json(frozen))
    result = run_cli("verify-frozen", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 1
    assert "already contains" in result.stdout


def test_verify_chain_runs_non_fixed_point_check(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_template(repo)
    doc_path = repo / "prereg.json"
    doc_path.write_bytes(cb.canonical_json(frozen))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "add prereg")
    frozen["harness_pins"]["mumei_demo_commit"] = repo_head(repo)
    doc_path.write_bytes(cb.canonical_json(frozen))
    result = run_cli("verify-chain", "--input", str(doc_path), "--repo-root", str(repo))
    assert result.returncode == 1
    assert "already contains" in result.stdout


def test_amendment_predating_freeze_rejected(tmp_path):
    """Blocking repro: amendment timestamp before the freeze must not pass."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    effective = amend_field(frozen, {"harness_pins.model": "m2"})
    amendment = make_amendment(
        0, cb.frozen_document_digest(frozen_bytes), effective,
        sorted(cb.json_diff_paths(frozen, effective)),
        "2020-01-01T00:00:00Z",
    )
    entries = [(amendment, cb.canonical_json(amendment), effective)]
    problems = cb.verify_amendment_chain(frozen_bytes, entries, repo)
    assert any("predates the freeze" in p for p in problems)


def test_amendment_effective_template_state_rejected(tmp_path):
    """Blocking repro: amendments must never unfreeze the document."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    effective = amend_field(frozen, {"state": "template", "created_at_utc": None})
    amendment = make_amendment(
        0, cb.frozen_document_digest(frozen_bytes), effective,
        sorted(cb.json_diff_paths(frozen, effective)),
    )
    entries = [(amendment, cb.canonical_json(amendment), effective)]
    problems = cb.verify_amendment_chain(frozen_bytes, entries, repo)
    assert any("immutable" in p or "must remain frozen" in p for p in problems)


@pytest.mark.parametrize("field", ["schema", "measurement_id"])
def test_amendment_immutable_identity_fields(tmp_path, field):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    effective = amend_field(frozen, {field: "mutated-identity"})
    amendment = make_amendment(
        0, cb.frozen_document_digest(frozen_bytes), effective,
        sorted(cb.json_diff_paths(frozen, effective)),
    )
    entries = [(amendment, cb.canonical_json(amendment), effective)]
    problems = cb.verify_amendment_chain(frozen_bytes, entries, repo)
    assert any("immutable" in p for p in problems)


def test_amendment_harness_field_still_amendable_positive_control(tmp_path):
    """Positive control: harness pin corrections remain valid amendments."""
    repo = make_git_repo(tmp_path)
    frozen_bytes, entries = make_chain(repo, tmp_path)
    assert cb.verify_amendment_chain(frozen_bytes, entries, repo) == []


def test_freeze_cli_rejects_same_output_and_receipt(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    same = repo / "prereg.json"
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(same),
        "--receipt-output", str(same),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "different paths" in result.stdout


def test_freeze_cli_rejects_symlink_output(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    dangling = repo / "prereg.json"
    dangling.symlink_to(tmp_path / "nowhere")
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(dangling),
        "--receipt-output", str(repo / "receipt.json"),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "symlink" in result.stdout


def test_freeze_cli_rejects_output_outside_repo(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(tmp_path / "frozen.json"),
        "--receipt-output", str(repo / "receipt.json"),
        "--mumei-version", "0.1.0", "--z3-version", "4.12.4",
        "--model", "test-model", "--endpoint", "https://example.invalid/v1",
        "--temperature", "0.0", "--verifier-binary", str(verifier),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "escapes the repository" in result.stdout


def test_receipt_consistency_with_frozen_document(tmp_path):
    """Blocking repro: receipt fields must match the frozen document values."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt = cb.build_freeze_receipt(frozen_bytes, frozen["cohort"]["corpus_digest"], SCRIPT)
    receipt["mumei_demo_base_commit"] = frozen["harness_pins"]["mumei_demo_commit"]
    assert cb.validate_freeze_receipt(receipt, frozen_bytes, SCRIPT, frozen_doc=frozen) == []
    receipt["corpus_digest"] = "0" * 64
    problems = cb.validate_freeze_receipt(receipt, frozen_bytes, SCRIPT, frozen_doc=frozen)
    assert any("cohort digest" in p for p in problems)


def test_verify_binding_evidence_commit_must_contain_artifacts(tmp_path):
    """Blocking repro: evidence commit ancestry alone does not bind artifact bytes."""
    repo = make_git_repo(tmp_path)
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    # write artifacts into repo but do NOT commit them; evidence commit is HEAD without them
    frozen_path = repo / "prereg.json"
    frozen_path.write_bytes(frozen_bytes)
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_bytes(receipt_bytes)
    binding_path = repo / "binding.json"
    write_json(binding_path, binding)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        "--repo-root", str(repo),
    )
    assert result.returncode == 1
    assert "does not contain" in result.stdout


def test_verify_binding_happy_path_with_committed_artifacts(tmp_path):
    """Positive control: committed artifacts pass the evidence-commit binding.

    Non-vacuous: the evidence commit (ancestor of HEAD) contains frozen +
    amendment bytes byte-identical to the verified artifacts, and the binding
    document is committed and clean at HEAD.
    """
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stdout + result.stderr


# ---------------------------------------------------------------------------
# Evidence-commit bytes binding / parent walk / read-before-validate regressions
# ---------------------------------------------------------------------------


def _committed_binding_setup(repo, tmp_path):
    binding, frozen_bytes, entries, receipt_bytes, effectives = make_binding(repo, tmp_path)
    frozen_path = repo / "prereg.json"
    frozen_path.write_bytes(frozen_bytes)
    receipt_path = repo / "receipt.json"
    receipt_path.write_bytes(receipt_bytes)
    binding_path = repo / "binding.json"
    write_json(binding_path, binding)
    amendment_args = []
    for index, ((doc, raw), effective_raw) in enumerate(zip(entries, effectives)):
        path = repo / f"amendment-{index}.json"
        path.write_bytes(raw)
        amendment_args.extend(["--amendments", str(path)])
        effective_path = repo / f"effective-{index}.json"
        effective_path.write_bytes(effective_raw)
        amendment_args.extend(["--effective-docs", str(effective_path)])
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "protocol artifacts")
    binding["evidence_commit"] = repo_head(repo)
    write_json(binding_path, binding)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "binding document")
    return binding, binding_path, frozen_path, amendment_args, receipt_path


def test_evidence_commit_bytes_binding_frozen_mutation_detected(tmp_path):
    """Dirty rewriting frozen bytes after the evidence commit must fail closed."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    doc = json.loads(frozen_path.read_bytes())
    doc["hypothesis"] = "tampered after commit"
    frozen_path.write_bytes(cb.canonical_json(doc))
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "tree bytes" in result.stdout


def test_evidence_commit_bytes_binding_amendment_mutation_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    amendment_path = repo / "amendment-0.json"
    doc = json.loads(amendment_path.read_bytes())
    doc["rationale"] = "tampered rationale"
    amendment_path.write_bytes(cb.canonical_json(doc))
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0


def test_evidence_commit_bytes_binding_binding_field_mutation_detected(tmp_path):
    """Non-self-referential binding fields must match the commit tree bytes."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    mutated = json.loads(binding_path.read_bytes())
    mutated["execution_start_utc"] = "2099-01-01T04:00:00Z"
    write_json(binding_path, mutated)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "bytes at HEAD differ" in result.stdout


def test_evidence_commit_bytes_binding_happy_path(tmp_path):
    """Positive control: byte-identical committed artifacts pass."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stdout


def test_freeze_output_parent_walk_nested_symlink_detected(tmp_path):
    """A symlink above a real directory ancestor must still be caught."""
    repo = make_git_repo(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    link = repo / "sneaky-link"
    link.symlink_to(outside)
    (outside / "sub").mkdir()
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "committed symlink")
    # nested real dir inside the symlinked tree — the walk must reach the symlink
    target = link / "sub" / "frozen.json"
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(target),
        "--receipt-output", str(repo / "receipt.json"),
        "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
        "--model", "m", "--endpoint", "https://example.com", "--temperature", "0.0",
        "--verifier-binary", str(verifier),
    )
    assert result.returncode != 0
    assert "symlink" in result.stdout
    assert not (outside / "sub" / "frozen.json").exists()

def test_freeze_intervention_symlink_not_read(tmp_path):
    """A symlinked intervention artifact must fail closed before digest pinning."""
    repo = make_git_repo(tmp_path)
    outside = tmp_path / "outside-diff"
    outside.write_text("outside bytes", encoding="utf-8")
    link = repo / "interventions"
    link.mkdir(exist_ok=True)
    artifact_link = link / "treatment.diff"
    if artifact_link.exists() or artifact_link.is_symlink():
        artifact_link.unlink()
    artifact_link.symlink_to(outside)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "symlinked intervention artifact")
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(repo / "frozen.json"),
        "--receipt-output", str(repo / "receipt.json"),
        "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
        "--model", "m", "--endpoint", "https://example.com", "--temperature", "0.0",
        "--verifier-binary", str(verifier),
    )
    assert result.returncode != 0
    assert "symlink" in result.stdout

def test_freeze_intervention_uncommitted_rejected(tmp_path):
    """Intervention artifact bytes must be committed before the freeze digests them."""
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    diff_path = repo / "interventions" / "treatment.diff"
    if diff_path.exists():
        diff_path.unlink()
    diff_path.write_text("uncommitted diff", encoding="utf-8")
    git(repo, "rm", "-q", "--cached", "interventions/treatment.diff")
    git(repo, "add", "interventions/treatment.diff")
    git(repo, "commit", "-q", "-m", "baseline artifact")
    # dirty-rewrite the artifact bytes without committing — the working tree
    # bytes differ from the committed bytes and the freeze must refuse
    diff_path.write_text("dirty uncommitted diff", encoding="utf-8")
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(repo / "frozen.json"),
        "--receipt-output", str(repo / "receipt.json"),
        "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
        "--model", "m", "--endpoint", "https://example.com", "--temperature", "0.0",
        "--verifier-binary", str(verifier),
    )
    assert result.returncode != 0


# ---------------------------------------------------------------------------
# Binding redesign regressions: ordering, effective-docs, repo-outside closure
# ---------------------------------------------------------------------------


def test_binding_zero_amendment_execution_before_freeze_rejected(tmp_path):
    """Ordering hole repro: freeze -> execution ordering holds even with zero amendments."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt_bytes = make_receipt_bytes(repo, frozen_bytes)
    binding = {
        "schema": cb.EXECUTION_BINDING_SCHEMA,
        "frozen_doc_sha256": cb.frozen_document_digest(frozen_bytes),
        "amendment_chain_digests": [],
        "execution_start_utc": "2020-01-01T00:00:00Z",  # long before the freeze
        "evidence_commit": repo_head(repo),
        "freeze_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
    }
    problems = cb.execution_binding_problems(binding, frozen_bytes, [], repo, receipt_bytes=receipt_bytes)
    assert any("created_at_utc" in p and "not before execution_start_utc" in p for p in problems), problems


def test_binding_zero_amendment_valid_ordering_accepted(tmp_path):
    """Positive control: post-freeze execution start with zero amendments passes ordering."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt_bytes = make_receipt_bytes(repo, frozen_bytes)
    binding = {
        "schema": cb.EXECUTION_BINDING_SCHEMA,
        "frozen_doc_sha256": cb.frozen_document_digest(frozen_bytes),
        "amendment_chain_digests": [],
        "execution_start_utc": "2099-01-01T03:00:00Z",
        "evidence_commit": repo_head(repo),
        "freeze_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
    }
    problems = cb.execution_binding_problems(binding, frozen_bytes, [], repo, receipt_bytes=receipt_bytes)
    assert not any("created_at_utc" in p for p in problems), problems


def test_verify_binding_requires_effective_docs_with_amendments(tmp_path):
    """Effective docs are mandatory on the binding path whenever amendments exist."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    stripped = [arg for pair in zip(amendment_args[::2], amendment_args[1::2]) for arg in pair if arg != "--effective-docs"]
    # simpler: drop every effective-docs flag and its value
    filtered = []
    skip = False
    for index, arg in enumerate(amendment_args):
        if arg == "--effective-docs":
            skip = True
            continue
        if skip:
            skip = False
            continue
        filtered.append(arg)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *filtered, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "effective-docs are mandatory" in result.stdout


def test_verify_binding_substituted_effective_doc_detected(tmp_path):
    """A substituted effective document must break the chain validation on the binding path."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    effective_path = repo / "effective-0.json"
    doc = json.loads(effective_path.read_bytes())
    doc["hypothesis"] = "substituted effective document"
    effective_path.write_bytes(cb.canonical_json(doc))
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "chain" in result.stdout


def test_verify_binding_repo_outside_frozen_fails_closed(tmp_path):
    """Fail-open repro: a frozen document outside the repo must not skip the tree binding."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    outside_frozen = tmp_path / "outside-frozen.json"
    outside_frozen.write_bytes(frozen_path.read_bytes())
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(outside_frozen),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "outside the repository root" in result.stdout


def test_verify_binding_repo_outside_amendment_fails_closed(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    outside_amendment = tmp_path / "outside-amendment.json"
    outside_amendment.write_bytes((repo / "amendment-0.json").read_bytes())
    outside_effective = tmp_path / "outside-effective.json"
    outside_effective.write_bytes((repo / "effective-0.json").read_bytes())
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        "--amendments", str(outside_amendment), "--effective-docs", str(outside_effective),
        "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "outside the repository root" in result.stdout


def test_verify_binding_nonfixed_point_detected(tmp_path):
    """A frozen document path already present in the base commit tree is void."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    frozen_bytes = cb.canonical_json(frozen)
    receipt_bytes = make_receipt_bytes(repo, frozen_bytes)
    binding = {
        "schema": cb.EXECUTION_BINDING_SCHEMA,
        "frozen_doc_sha256": cb.frozen_document_digest(frozen_bytes),
        "amendment_chain_digests": [],
        "execution_start_utc": "2099-01-01T03:00:00Z",
        "evidence_commit": repo_head(repo),
        "freeze_receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
    }
    # place the frozen document at a path that already exists in the base commit
    # tree — the non-fixed-point violation this check exists to catch
    frozen_path = repo / "interventions" / "treatment.diff"
    frozen_path.write_bytes(frozen_bytes)
    binding_path = repo / "binding.json"
    write_json(binding_path, binding)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "binding commit")
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_bytes(receipt_bytes)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "non-fixed-point" in result.stdout or "base commit" in result.stdout, result.stdout



def test_verify_binding_repo_outside_receipt_fails_closed(tmp_path):
    """Receipt outside the repo must not skip the evidence commit tree binding."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    outside_receipt = tmp_path / "outside-receipt.json"
    outside_receipt.write_bytes(receipt_path.read_bytes())
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(outside_receipt),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "outside the repository root" in result.stdout


def test_verify_binding_repo_outside_effective_doc_fails_closed(tmp_path):
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    outside_effective = tmp_path / "outside-effective.json"
    outside_effective.write_bytes((repo / "effective-0.json").read_bytes())
    filtered = []
    skip = False
    for arg in amendment_args:
        if skip:
            skip = False
            continue
        if arg == "--effective-docs":
            filtered.extend(["--effective-docs", str(outside_effective)])
            skip = True
            continue
        filtered.append(arg)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *filtered, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "outside the repository root" in result.stdout


def test_verify_binding_receipt_bytes_mismatch_detected(tmp_path):
    """Receipt bytes differing from the evidence commit tree bytes must fail."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    doc = json.loads(receipt_path.read_bytes())
    doc["frozen_at_utc"] = "2099-01-01T00:00:00Z"
    receipt_path.write_bytes(cb.canonical_json(doc))
    # receipt digest pin in binding must follow the working bytes so the
    # tree-bytes comparison is what isolates the mismatch
    binding["freeze_receipt_sha256"] = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
    write_json(binding_path, binding)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "drifted receipt bytes")
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "tree bytes" in result.stdout


def test_verify_binding_effective_doc_bytes_mismatch_detected(tmp_path):
    """Effective doc working bytes drifting from the evidence commit tree must fail."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    # the effective document is part of the final protocol the executor binds to:
    # drift its working bytes after the evidence commit without recommitting, so
    # the raw tree-bytes comparison (not the chain) isolates the mismatch
    effective_path = repo / "effective-0.json"
    doc = json.loads(effective_path.read_bytes())
    doc["harness_pins"]["temperature"] = 0.5
    effective_path.write_bytes(cb.canonical_json(doc))
    # keep chain validation neutral by pinning the drifted effective bytes into
    # the amendment artifact as well, committed so only the tree comparison fires
    amendment_path = repo / "amendment-0.json"
    amendment = json.loads(amendment_path.read_bytes())
    amendment["amended_document_sha256"] = hashlib.sha256(effective_path.read_bytes()).hexdigest()
    amendment_path.write_bytes(cb.canonical_json(amendment))
    binding["amendment_chain_digests"] = [hashlib.sha256(amendment_path.read_bytes()).hexdigest()]
    write_json(binding_path, binding)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "tree bytes" in result.stdout, result.stdout



def test_verify_binding_in_repo_symlink_rejected(tmp_path):
    """An in-repo symlinked artifact path must not satisfy closed artifact identity."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    link = repo / "prereg-link.json"
    link.symlink_to(frozen_path.name)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(link),
        "--receipt", str(receipt_path),
        *amendment_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0
    assert "symlink" in result.stdout


def test_verify_binding_repeated_amendment_flags_not_dropped(tmp_path):
    """argparse last-wins must not silently drop repeated amendment flags."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    dup_args = [
        "--amendments", str(repo / "amendment-0.json"),
        "--amendments", str(repo / "amendment-0.json"),
        "--effective-docs", str(repo / "effective-0.json"),
        "--effective-docs", str(repo / "effective-0.json"),
    ]
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        *dup_args, "--repo-root", str(repo),
    )
    assert result.returncode != 0


def test_verify_binding_single_occurrence_multi_file_form(tmp_path):
    """Positive control: one --amendments occurrence with multiple files works."""
    repo = make_git_repo(tmp_path)
    binding, binding_path, frozen_path, amendment_args, receipt_path = _committed_binding_setup(repo, tmp_path)
    result = run_cli(
        "verify-binding", "--binding", str(binding_path), "--input", str(frozen_path),
        "--receipt", str(receipt_path),
        "--amendments", str(repo / "amendment-0.json"),
        "--effective-docs", str(repo / "effective-0.json"),
        "--repo-root", str(repo),
    )
    assert result.returncode == 0, result.stdout


def test_endpoint_whitespace_control_rejected(tmp_path):
    """Adversarial repro: newline/control characters in the endpoint must fail closed."""
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    for evil in ("https://example.com/\ninjected", "https://example.com/ x", "https://example.com/\x7f".encode().decode("unicode_escape")):
        result = run_cli(
            "freeze", "--input", str(input_path), "--output", str(repo / "frozen-evil.json"),
            "--receipt-output", str(repo / "receipt-evil.json"),
            "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
            "--model", "m", "--endpoint", evil, "--temperature", "0.0",
            "--verifier-binary", str(verifier),
        )
        assert result.returncode != 0, evil
        assert not (repo / "frozen-evil.json").exists()


def test_endpoint_clean_positive_control(tmp_path):
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(repo / "frozen-ok.json"),
        "--receipt-output", str(repo / "receipt-ok.json"),
        "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
        "--model", "m", "--endpoint", "https://example.com/v1/endpoint", "--temperature", "0.0",
        "--verifier-binary", str(verifier),
    )
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("command", ["validate", "verify-frozen", "verify-chain"])
def test_cli_directory_input_no_crash(tmp_path, command):
    """Malformed input (a directory) must be a structured failure, never a traceback."""
    repo = make_git_repo(tmp_path)
    args = {"validate": ["--input", str(repo)], "verify-frozen": ["--input", str(repo)],
            "verify-chain": ["--input", str(repo)]}[command]
    result = run_cli(command, *args, "--repo-root", str(repo))
    assert result.returncode == 1
    assert "Traceback" not in result.stderr


# ---------------------------------------------------------------------------
# assume-unchanged bypass / partial-artifact write regressions
# ---------------------------------------------------------------------------


def test_assume_unchanged_corpus_mutation_detected(tmp_path):
    """c91a repro: mutate + git update-index --assume-unchanged must not pass validation."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    corpus_rel = frozen["cohort"]["corpus_relpath"]
    victim = repo / corpus_rel / "case-one.mm"
    victim.write_text("mutated after pin generation", encoding="utf-8")
    git(repo, "update-index", "--assume-unchanged", f"{corpus_rel}/case-one.mm")
    # repin the document so the pinned digest matches the mutated working bytes —
    # only the direct HEAD-bytes comparison can catch this
    victim_pin = None
    for entry in frozen["cohort"]["corpus_entries"]:
        if entry["path"] == "case-one.mm":
            entry["sha256"] = hashlib.sha256(victim.read_bytes()).hexdigest()
            entry["bytes"] = len(victim.read_bytes())
            victim_pin = entry
    frozen["cohort"]["corpus_digest"] = cb.corpus_digest(frozen["cohort"]["corpus_entries"])
    problems = cb.validate_preregistration(frozen, repo)
    assert any("committed bytes at HEAD differ" in p for p in problems), problems


def test_assume_unchanged_intervention_mutation_detected(tmp_path):
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    artifact = repo / "interventions" / "treatment.diff"
    artifact.write_text("mutated diff bytes", encoding="utf-8")
    git(repo, "update-index", "--assume-unchanged", "interventions/treatment.diff")
    arm = next(a for a in frozen["arms"] if a["role"] == "treatment")
    arm["intervention"]["artifact_sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    problems = cb.validate_preregistration(frozen, repo)
    assert any("committed bytes at HEAD differ" in p for p in problems), problems


def test_committed_bytes_positive_control(tmp_path):
    """Positive control: untouched committed inputs pass the direct byte binding."""
    repo = make_git_repo(tmp_path)
    frozen = freeze_doc(repo, tmp_path)
    problems = cb.validate_preregistration(frozen, repo)
    assert not any("committed bytes at HEAD differ" in p for p in problems), problems


@pytest.mark.parametrize("missing", ["output-parent", "receipt-parent", "both"])
def test_freeze_missing_parent_no_partial_artifacts(tmp_path, missing):
    """Missing output parents must fail preflight with no partial pair left behind."""
    repo = make_git_repo(tmp_path)
    template = make_freezable_template(repo)
    input_path = write_json(tmp_path / "template.json", template)
    verifier = make_verifier_binary(tmp_path)
    out = repo / "no-such-dir" / "frozen.json"
    rcp = repo / "receipt.json"
    if missing == "receipt-parent":
        out = repo / "frozen.json"
        rcp = repo / "no-such-dir" / "receipt.json"
    elif missing == "both":
        rcp = repo / "no-such-dir-2" / "receipt.json"
    result = run_cli(
        "freeze", "--input", str(input_path), "--output", str(out),
        "--receipt-output", str(rcp),
        "--repo-root", str(repo), "--mumei-version", "0.1.0", "--z3-version", "4.12",
        "--model", "m", "--endpoint", "https://example.com", "--temperature", "0.0",
        "--verifier-binary", str(verifier),
    )
    assert result.returncode != 0
    assert "Traceback" not in result.stderr
    assert not out.exists()
    assert not rcp.exists()
    leftovers = [p for p in repo.rglob("*") if p.name.startswith("tmp")]
    assert not leftovers, leftovers
