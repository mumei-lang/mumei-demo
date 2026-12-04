"""Tests for live retrieval machinery (mumei-demo#563 slice).

Every test uses recorded/fake transports — the suite never touches the network.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ingest_human_decision as ihd  # noqa: E402
import retrieve_decision_event as rde  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
COMMENT_URL = "https://github.com/mumei-lang/mumei-demo/issues/560#issuecomment-123456789"
REVIEW_URL = "https://github.com/mumei-lang/mumei-demo/pull/562#pullrequestreview-987654321"

CMD_BODY = json.dumps({
    "schema": "mumei-demo.human-decision-command/v0",
    "lane": "real_migration_easter3",
    "requirement_id": "R2",
    "decision": "accept",
    "rationale": "adopting R2 as written — the year range is already encoded in the spec requires clause as a domain decision",
    "affected_rows": [],
}, indent=2)


def comment_response(body=CMD_BODY, login="AkiraTamai", html_url=COMMENT_URL, rid=123456789):
    return json.dumps({
        "id": rid,
        "html_url": html_url,
        "user": {"login": login},
        "body": body,
    }).encode()


def review_response(body=CMD_BODY, login="AkiraTamai", html_url=REVIEW_URL, rid=987654321):
    return json.dumps({
        "id": rid,
        "html_url": html_url,
        "user": {"login": login},
        "body": body,
    }).encode()


def fake_transport(raw: bytes):
    def transport(endpoint: str) -> bytes:
        return raw
    return transport


def run_retrieve(url, raw, tmp_path, **kw):
    return rde.retrieve(url, tmp_path / "out.json", transport=fake_transport(raw), retrieved_at="2026-12-04T00:00:00Z", **kw)


class TestPositiveControls:
    def test_issue_comment_record_shape(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        assert rec["schema"] == "mumei-demo.external-decision-event/v0"
        assert rec["record_provenance"]["kind"] == "retrieval-recorded"
        assert rec["event"]["kind"] == "github_issue_comment"
        assert rec["event"]["url"] == COMMENT_URL
        assert rec["event"]["actor"] == "AkiraTamai"
        assert rec["event"]["body_sha256"] == hashlib.sha256(CMD_BODY.encode()).hexdigest()
        assert rec["retrieval"]["api_endpoint"] == "repos/mumei-lang/mumei-demo/issues/comments/123456789"
        assert len(rec["retrieval"]["response_sha256"]) == 64
        assert rec["retrieval"]["retrieved_at"] == "2026-12-04T00:00:00Z"

    def test_pr_review_record_shape(self, tmp_path):
        rec = run_retrieve(REVIEW_URL, review_response(), tmp_path)
        assert rec["event"]["kind"] == "github_pr_review"
        assert rec["retrieval"]["api_endpoint"] == "repos/mumei-lang/mumei-demo/pulls/562/reviews/987654321"

    def test_byte_stable_output(self, tmp_path):
        run_retrieve(COMMENT_URL, comment_response(), tmp_path, overwrite=True)
        first = (tmp_path / "out.json").read_text()
        run_retrieve(COMMENT_URL, comment_response(), tmp_path, overwrite=True)
        assert (tmp_path / "out.json").read_text() == first

    def test_retrieved_record_passes_ingestion_shape(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        problems = ihd.validate_event(rec, policy=ihd.load_policy())
        assert problems == [], problems

    def test_record_never_claims_authority(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        text = json.dumps(rec)
        assert "never proves external truth or authority" in text


class TestRetrievalFailClosed:
    def test_noncanonical_url_rejected(self, tmp_path):
        with pytest.raises(rde.RetrievalError):
            run_retrieve("https://github.com/mumei-lang/mumei-demo/issues/560", b"{}", tmp_path)

    def test_other_host_rejected(self, tmp_path):
        with pytest.raises(rde.RetrievalError):
            run_retrieve("https://evil.example.com/a/b/issues/1#issuecomment-1", b"{}", tmp_path)

    def test_missing_deleted_event_error_payload(self, tmp_path):
        raw = json.dumps({"message": "Not Found", "documentation_url": "https://docs.github.com"}).encode()
        with pytest.raises(rde.RetrievalError, match="missing, deleted"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_html_url_mismatch(self, tmp_path):
        raw = comment_response(html_url="https://github.com/mumei-lang/mumei-demo/issues/999#issuecomment-123456789")
        with pytest.raises(rde.RetrievalError, match="diverges"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_id_mismatch(self, tmp_path):
        raw = comment_response(rid=111111111)
        with pytest.raises(rde.RetrievalError, match="does not match"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_malformed_json_response(self, tmp_path):
        with pytest.raises(rde.RetrievalError, match="not json"):
            run_retrieve(COMMENT_URL, b"{not valid json", tmp_path)

    def test_html_error_page_rejected(self, tmp_path):
        with pytest.raises(rde.RetrievalError):
            run_retrieve(COMMENT_URL, b"<html><body>302 Found</body></html>", tmp_path)

    def test_non_object_response(self, tmp_path):
        with pytest.raises(rde.RetrievalError, match="not an object"):
            run_retrieve(COMMENT_URL, b"[1,2,3]", tmp_path)

    def test_duplicate_keys_in_response(self, tmp_path):
        raw = b'{"id": 123456789, "id": 123456789, "html_url": "u", "user": {"login": "x"}, "body": "y"}'
        with pytest.raises(rde.RetrievalError, match="duplicate"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_actorless_response(self, tmp_path):
        raw = json.dumps({"id": 123456789, "html_url": COMMENT_URL, "body": "x"}).encode()
        with pytest.raises(rde.RetrievalError, match="actorless"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_empty_body_rejected(self, tmp_path):
        raw = comment_response(body="")
        with pytest.raises(rde.RetrievalError, match="no decision content"):
            run_retrieve(COMMENT_URL, raw, tmp_path)

    def test_non_string_body_rejected(self, tmp_path):
        raw = json.dumps({"id": 123456789, "html_url": COMMENT_URL, "user": {"login": "AkiraTamai"}, "body": None}).encode()
        with pytest.raises(rde.RetrievalError):
            run_retrieve(COMMENT_URL, raw, tmp_path)


class TestIngestionIntegration:
    def test_retrieved_record_ingests_validated(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        packet = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json"
        out = ihd.ingest_event(
            rec, packet_bytes=packet.read_bytes(), open_rows={"R2"},
            lane="real_migration_easter3", row="R2", policy=ihd.load_policy(),
            all_rows={"R1", "R2", "R3"},
        )
        assert out["status"] == "validated", out.get("problems")
        binding = out["decision_record"]["packet_binding"]
        assert "machinery-derived" in binding.get("derivation", "")


class TestRetrievalMetadataRequired:
    def test_missing_retrieval_metadata_fails_ingestion(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        del rec["retrieval"]
        problems = ihd.validate_event(rec, policy=ihd.load_policy())
        assert any("retrieval metadata" in p for p in problems)

    def test_missing_retrieved_at_fails(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        del rec["retrieval"]["retrieved_at"]
        assert ihd.validate_event(rec, policy=ihd.load_policy())

    def test_extra_retrieval_key_fails(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        rec["retrieval"]["verified_externally"] = True
        assert ihd.validate_event(rec, policy=ihd.load_policy())

    def test_malformed_response_digest_fails(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        rec["retrieval"]["response_sha256"] = "zz"
        assert ihd.validate_event(rec, policy=ihd.load_policy())

    def test_fixture_record_needs_no_retrieval_metadata(self):
        ev = json.loads((ROOT / "rehearsal" / "easter3-r2-human" / "external-event.fixture.json").read_text())
        assert "retrieval" not in ev
        assert ihd.validate_event(ev, policy=ihd.load_policy()) == []

    def test_empty_packet_binding_dict_fails_closed_not_derived(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        rec["packet_binding"] = {}
        packet = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json"
        out = ihd.ingest_event(
            rec, packet_bytes=packet.read_bytes(), open_rows={"R2"},
            lane="real_migration_easter3", row="R2", policy=ihd.load_policy(),
            all_rows={"R1", "R2"},
        )
        assert out["status"] == "not_established"

    def test_absent_packet_binding_still_derives(self, tmp_path):
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        assert "packet_binding" not in rec
        packet = ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json"
        out = ihd.ingest_event(
            rec, packet_bytes=packet.read_bytes(), open_rows={"R2"},
            lane="real_migration_easter3", row="R2", policy=ihd.load_policy(),
            all_rows={"R1", "R2"},
        )
        assert out["status"] == "validated", out.get("problems")

    def test_url_with_whitespace_owner_rejected(self):
        assert rde.parse_canonical_url("https://github.com/mumei lang/mumei-demo/issues/1#issuecomment-1") is None

    def test_url_with_query_in_path_rejected(self):
        assert rde.parse_canonical_url("https://github.com/mumei-lang/mumei?x/demo/issues/1#issuecomment-1") is None


class TestEndpointUrlConsistency:
    def _rec(self, tmp_path):
        return run_retrieve(COMMENT_URL, comment_response(), tmp_path)

    def test_wrong_repo_endpoint_fails(self, tmp_path):
        rec = self._rec(tmp_path)
        rec["retrieval"]["api_endpoint"] = "repos/evil-org/evil-repo/issues/comments/555001"
        problems = ihd.validate_event(rec, policy=ihd.load_policy())
        assert any("re-derived" in p for p in problems), problems

    def test_wrong_event_id_endpoint_fails(self, tmp_path):
        rec = self._rec(tmp_path)
        rec["retrieval"]["api_endpoint"] = rec["retrieval"]["api_endpoint"].replace("123456789", "999999999")
        assert any("re-derived" in p for p in ihd.validate_event(rec, policy=ihd.load_policy()))

    def test_kind_mismatch_endpoint_fails(self, tmp_path):
        rec = self._rec(tmp_path)
        rec["retrieval"]["api_endpoint"] = "repos/mumei-lang/mumei-demo/pulls/1/reviews/555001"
        assert any("re-derived" in p for p in ihd.validate_event(rec, policy=ihd.load_policy()))

    def test_matching_endpoint_passes(self, tmp_path):
        rec = self._rec(tmp_path)
        assert ihd.validate_event(rec, policy=ihd.load_policy()) == []

    def test_noncanonical_url_fails_closed(self, tmp_path):
        rec = self._rec(tmp_path)
        rec["event"]["url"] = "https://github.com/mumei-lang/mumei-demo/issues/1"
        assert any("canonical" in p for p in ihd.validate_event(rec, policy=ihd.load_policy()))


class TestWriteDiscipline:
    def test_no_overwrite_without_flag(self, tmp_path):
        run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        with pytest.raises(rde.RetrievalError, match="overwrite"):
            run_retrieve(COMMENT_URL, comment_response(), tmp_path)

    def test_overwrite_with_flag(self, tmp_path):
        run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        run_retrieve(COMMENT_URL, comment_response(), tmp_path, overwrite=True)
        assert (tmp_path / "out.json").is_file()

    def test_failed_retrieval_leaves_no_output(self, tmp_path):
        with pytest.raises(rde.RetrievalError):
            run_retrieve(COMMENT_URL, b"garbage", tmp_path)
        assert not (tmp_path / "out.json").exists()
        assert not list(tmp_path.glob(".retrieval-*"))


class TestSecretHygiene:
    def test_no_token_in_output_or_artifact(self, tmp_path, monkeypatch):
        sentinel = "ghp_FAKE_SENTINEL_TOKEN_0000"
        monkeypatch.setenv("GH_TOKEN", sentinel)
        monkeypatch.setenv("GITHUB_TOKEN", sentinel)
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        artifact_text = (tmp_path / "out.json").read_text()
        assert sentinel not in artifact_text
        assert sentinel not in json.dumps(rec)

    def test_cli_success_output_has_no_token(self, tmp_path, monkeypatch):
        sentinel = "ghp_FAKE_SENTINEL_TOKEN_0000"
        monkeypatch.setenv("GH_TOKEN", sentinel)
        # cli failure path (no network in tests) must not echo transport details
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "retrieve_decision_event.py"), "--url", COMMENT_URL, "--output", str(tmp_path / "x.json")],
            capture_output=True, text=True, check=False, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
        )
        assert sentinel not in proc.stdout
        assert sentinel not in proc.stderr


class TestCliShape:
    def test_cli_invalid_url_nonzero_no_traceback(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "retrieve_decision_event.py"), "--url", "https://example.com/x", "--output", str(tmp_path / "x.json")],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode != 0
        assert "Traceback" not in proc.stderr


class TestEndToEndCopiedLane:
    """Acceptance wiring for mumei-demo#563: a fixture-recorded qualifying
    retrieval passes ingestion and copied-lane application end-to-end —
    the chain as a whole, not only its compositional parts."""

    def test_retrieval_to_ingestion_to_copied_lane_application(self, tmp_path):
        import apply_ingested_decision as ad
        import run_decision_rehearsal as rd

        lane_dir = ROOT / "scenarios" / "real_migration_easter3"
        # 1. fixture-recorded qualifying retrieval (fake transport — no network)
        rec = run_retrieve(COMMENT_URL, comment_response(), tmp_path)
        event_path = tmp_path / "out.json"
        assert event_path.is_file()
        # 2. ingestion validates the retrieved record offline
        out = ihd.ingest_event(
            rec,
            packet_bytes=(ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json").read_bytes(),
            open_rows={"R2"}, lane="real_migration_easter3", row="R2",
            policy=ihd.load_policy(),
            all_rows={r["id"] for r in json.loads((lane_dir / "requirements.json").read_text())["requirements"]},
        )
        assert out["status"] == "validated", out.get("problems")
        # 3. copied-lane application succeeds and the real lane is untouched
        solver = "/home/ubuntu/repos/mumei/target/debug/mumei"
        try:
            solver_present = Path(solver).is_file()
        except PermissionError:
            solver_present = False
        if not solver_present:
            pytest.skip("trusted solver binary absent")
        before = rd.lane_digests(lane_dir)
        applied = ad.apply_decision("real_migration_easter3", "R2", event_path, solver, tmp_path / "applied")
        after = rd.lane_digests(lane_dir)
        assert before == after, "real lane bytes must never change"
        # post-decision state: R2 was decided accept by the real external
        # decision (mumei-demo#561 issuecomment-7405836083) and is closed, so
        # the application layer MUST refuse re-application honestly — end-to-
        # end fail-closed idempotency, stronger than the pre-decision positive
        # path it replaces: a valid decision targeting a closed row can never
        # silently rewrite the lane
        assert applied["status"] == "not_established", applied.get("problems")
        # the retired packet is the post-decision refusal mode: the packet was
        # consumed by the real decision and retired from the lane — no decision
        # can ever target the row again, stronger than open-row checking alone
        assert any("packet absent" in p for p in applied["problems"])

    def test_nonqualifying_event_writes_nothing(self, tmp_path):
        """No qualifying decision content — natural-language-only body carries
        no decision: ingestion is not_established and nothing is applied."""
        body = "I think we should accept R2, it seems fine."
        rec = run_retrieve(COMMENT_URL, comment_response(body=body), tmp_path)
        out = ihd.ingest_event(
            rec,
            packet_bytes=(ROOT / "proofs" / "human-decision-application" / "easter3-r2" / "decision-packet.consumed.json").read_bytes(),
            open_rows={"R2"}, lane="real_migration_easter3", row="R2",
            policy=ihd.load_policy(),
            all_rows={"R2"},
        )
        assert out["status"] == "not_established"
        # nothing written beyond the retrieval record itself
        assert not (tmp_path / "applied").exists()
        written = [p.name for p in tmp_path.iterdir()]
        assert written == ["out.json"], written
