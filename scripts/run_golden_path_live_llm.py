#!/usr/bin/env python3
"""Golden path live LLM candidate-generation lane — observation lane runner.

Implements docs/analysis/2026-12-05-golden-path-live-llm-lane-design.md:
the consumer-facing product loop demonstrated end-to-end — an LLM proposes
contract candidates for payment-ledger atoms, machinery verifies them with
the real verifier (Z3), and verified evidence is packaged for human review.

Lane discipline:
- NEVER in CI: LLM nondeterminism is structurally incompatible with CI
  determinism. no workflow references this lane. tests are hermetic only
  (mock transport bytes), never a live endpoint.
- explicit opt-in: `--with-llm` is required for any live model call,
  consistent with the #667 permanent fix — environment key presence alone
  NEVER enters the LLM path. without `--with-llm` the lane runs in
  deterministic fixture mode (mock provider bytes) — always runnable,
  never degraded.
- observation lane, not a gate: no pass/fail semantics on LLM output
  quality. fail-closed applies to machinery integrity only.
- LLM output is untrusted draft bytes: parsed as data, never executed as
  text, never fed into any execution path. raw output bytes are persisted
  digest-pinned; reports carry digest+byte_count+verification outcome only,
  full text capped in length and only when explicitly requested.

Cost evidence (observability, never CI): model name, request token usage
when the provider reports it, and metering metadata are recorded in a
digest-pinned artifact per lane execution.

Scope (design review answer): payment-ledger migration only, one atom
bundle (split_cents) — minimal surface.

Boundary: nothing in this lane is correctness, adequacy, approval,
defect-detection, or semantic-equivalence evidence. verification outcomes
are mechanical facts about the ported candidate bytes only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_iteration2_candidates import OpenRouterProvider, ProviderError, TemplateMockProvider, urllib_transport  # noqa: E402
from measure_replacement_recheck import substitute_contract  # noqa: E402
from mumei_verify import verify_text as production_verify_text  # noqa: E402

SCHEMA = "mumei-demo.golden-path-live-llm-lane/v0"
REPO = Path(__file__).resolve().parents[1]

FULL_TEXT_CAP = 4000

PROMPT_TEMPLATE = """You are drafting a Mumei contract candidate for a payment-ledger function.
The current reference contract for atom `{atom}` is:

requires: {requires};
ensures: {ensures};

Host function intent (python): split `amount_cents` equally among
`recipient_count` recipients, returning each recipient's share; the remainder
stays with the source. Non-negative amounts only.

Propose a STRENGTHENED contract candidate as strict JSON with exactly these keys:
{{"atom": "{atom}", "requires": "...", "ensures": "..."}}
Use only integer arithmetic over the parameters and `result`. Output JSON only.
"""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def usage_capture_transport(base_transport):
    """Wrap the provider transport to capture usage metering bytes when the
    provider reports them — observability only, never secret-bearing."""
    def transport(url, payload, headers, timeout):
        status, body = base_transport(url, payload, headers, timeout)
        usage = None
        try:
            doc = json.loads(body)
            u = doc.get("usage")
            if isinstance(u, dict):
                usage = {k: u[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens") if isinstance(u.get(k), int)}
        except Exception:
            usage = None
        transport.last_usage = usage
        return status, body
    transport.last_usage = None
    return transport


def load_atom_contract(mm_path: Path, atom: str) -> dict:
    import re
    text = mm_path.read_text()
    m = re.search(rf"^atom\s+{re.escape(atom)}\s*\((.*?)\)\s*->\s*(\w+)\n(.*?)(?=^atom|\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"atom {atom} not found in {mm_path} — fail closed")
    header = m.group(3)
    req = re.search(r"^(\s*requires:\s*)(.*?);\s*$", header, re.M | re.S)
    ens = re.search(r"^(\s*ensures:\s*)(.*?);\s*$", header, re.M | re.S)
    if not req or not ens:
        raise ValueError(f"atom {atom} clauses unparsable — fail closed")
    atom_text = text[m.start():m.end()]
    return {"requires": req.group(2).strip(), "ensures": ens.group(2).strip(), "port_text": atom_text}


def verify_text(mumei_bin: str, text: str, timeout: int = 120) -> dict:
    """Production verify semantics verbatim (mumei_verify.verify_text — same
    machinery as the measurement pipeline), with HOME isolated per invocation:
    the proof store at $HOME/.mumei/proof-store caches verdicts, so a shared
    HOME would make re-verification dishonest (cache-hit bytes, not solver
    evidence). z3_version presence is reported, never assumed."""
    with tempfile.TemporaryDirectory(prefix="gp-lane-home-") as fake_home:
        env_backup = os.environ.get("HOME")
        os.environ["HOME"] = fake_home
        try:
            return production_verify_text(mumei_bin, text, timeout)
        finally:
            if env_backup is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = env_backup


def run_lane(
    *,
    scenario_dir: Path,
    atom: str,
    mumei_bin: str,
    output_dir: Path,
    with_llm: bool,
    model: str,
    include_full_text: bool = False,
    transport=None,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    mm_path = scenario_dir / "mumei" / "payment_ledger.mm"
    contract = load_atom_contract(mm_path, atom)

    # provider selection — env presence NEVER enters the LLM path by itself
    if with_llm:
        if not (os.environ.get("LLM_API_KEY") or os.environ.get("OPENROUTER_API_KEY")):
            return {"status": "fail_closed", "reason": "--with-llm passed but no provider key is configured — env presence alone never enters the LLM path, and a missing key cannot enter it either"}
        provider = OpenRouterProvider(model=model, transport=usage_capture_transport(transport or urllib_transport))
        mode = "live-llm"
    else:
        provider = TemplateMockProvider()
        mode = "fixture"

    prompt = PROMPT_TEMPLATE.format(atom=atom, requires=contract["requires"], ensures=contract["ensures"])

    if mode == "fixture":
        # deterministic fixture path: mock drafts echo the reference contract —
        # the lane exercises the identical machinery without a live endpoint
        draft_text = json.dumps({"atom": atom, "requires": contract["requires"], "ensures": contract["ensures"]})
        usage = None
    else:
        try:
            draft_text = provider.complete(prompt, {})
        except ProviderError as exc:
            return {"status": "fail_closed", "reason": f"provider failure category only: {type(exc).__name__}"}
        usage = getattr(provider._transport, "last_usage", None)

    raw_bytes = draft_text.encode("utf-8")
    raw_digest = sha256_bytes(raw_bytes)
    (output_dir / "llm_output.untrusted.bytes").write_bytes(raw_bytes)

    # parse as data — untrusted draft bytes, never executed as text
    try:
        draft = json.loads(draft_text)
        assert isinstance(draft, dict) and isinstance(draft.get("requires"), str) and isinstance(draft.get("ensures"), str)
    except (json.JSONDecodeError, AssertionError):
        return {"status": "fail_closed", "reason": "LLM output unparseable as candidate JSON — observation data recorded, never a lane failure", "llm_output_sha256": raw_digest, "llm_output_bytes": len(raw_bytes)}

    # machinery verification: substitute candidate clauses into the vendored
    # port bytes — substitution invariants enforced by the shared machinery
    out = substitute_contract(contract["port_text"], atom, draft["requires"], draft["ensures"])
    if out is None:
        return {"status": "fail_closed", "reason": "contract substitution failed — port header structure unparsable", "llm_output_sha256": raw_digest}
    rendered_text, _header = out
    verdict = verify_text(mumei_bin, rendered_text)

    candidate_record = {
        "atom": atom,
        "requires": draft["requires"] if include_full_text or len(draft["requires"]) <= FULL_TEXT_CAP else draft["requires"][:FULL_TEXT_CAP] + "…[truncated]",
        "ensures": draft["ensures"] if include_full_text or len(draft["ensures"]) <= FULL_TEXT_CAP else draft["ensures"][:FULL_TEXT_CAP] + "…[truncated]",
        "full_text_included": include_full_text or (len(draft["requires"]) <= FULL_TEXT_CAP and len(draft["ensures"]) <= FULL_TEXT_CAP),
    }

    artifact = {
        "schema": SCHEMA,
        "boundary": "observation lane output — never correctness, adequacy, approval, defect-detection, or semantic-equivalence evidence; verification outcomes are mechanical facts about the ported candidate bytes only",
        "mode": mode,
        "opt_in": "--with-llm explicit" if with_llm else "fixture mode (no LLM)",
        "scenario": "real_migration_payment_ledger",
        "atom": atom,
        "llm_output": {
            "sha256": raw_digest,
            "byte_count": len(raw_bytes),
            "persistence": "raw untrusted bytes persisted digest-pinned at llm_output.untrusted.bytes; reports carry digest+byte_count+verification outcome only",
        },
        "cost_evidence": {
            "model": model if with_llm else "mock-deterministic-v0",
            "token_usage": usage,
            "metering_note": "observability only — provider-reported when available, never CI evidence",
        },
        "candidate": candidate_record,
        "verification": verdict,
        "rendered_spec_sha256": sha256_bytes(rendered_text.encode()),
        "reference_requires_sha256": sha256_bytes(contract["requires"].encode()),
        "reference_ensures_sha256": sha256_bytes(contract["ensures"].encode()),
        "human_review_handoff": "the human decides adoption — the lane never does; review proceeds per MIGRATION_REVIEW.md",
    }
    artifact_bytes = (json.dumps(artifact, indent=2, sort_keys=True) + "\n").encode()
    (output_dir / "lane_evidence.json").write_bytes(artifact_bytes)
    manifest = {
        "schema": SCHEMA + ".manifest",
        "artifacts": {
            "lane_evidence.json": {"sha256": sha256_bytes(artifact_bytes), "bytes": len(artifact_bytes)},
            "llm_output.untrusted.bytes": {"sha256": raw_digest, "bytes": len(raw_bytes)},
        },
    }
    (output_dir / "lane_manifest.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    return {"status": "complete", "mode": mode, "verification_outcome": verdict["outcome"], "evidence_dir": str(output_dir)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-dir", type=Path, default=REPO / "scenarios" / "real_migration_payment_ledger")
    parser.add_argument("--atom", default="split_cents")
    parser.add_argument("--mumei-bin", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--with-llm", action="store_true", help="explicit opt-in to live LLM generation — env presence alone never enters the LLM path")
    parser.add_argument("--model", default="openai/gpt-5.1")
    parser.add_argument("--include-full-text", action="store_true", help="include full candidate text beyond the length cap — opt-in only")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = run_lane(
        scenario_dir=args.scenario_dir,
        atom=args.atom,
        mumei_bin=args.mumei_bin,
        output_dir=args.output_dir,
        with_llm=args.with_llm,
        model=args.model,
        include_full_text=args.include_full_text,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
