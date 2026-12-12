#!/usr/bin/env python3
"""Implementation re-checking of replacement specifications against the reference ports.

Measurement lane for mumei-demo#541, implementing the accepted design of
mumei-agent `docs/analysis/2026-12-04-implementation-rechecking-feasibility.md`:
does a strengthened replacement contract separate the benchmark's reference
buggy/fixed implementations? Internal validation clean is not bug detection —
this lane re-runs the reference port bodies under the substituted contract.

Boundary: the reference ports were hand-written with knowledge of the defects,
so results measure contract separation power on reference implementations only —
never live defect detection, never original-language implementation correctness,
never specification adequacy, approval, or semantic equivalence. No LLM and no
network use; nothing is tuned against known false acceptances.

Deterministic and offline: every consumed artifact is digest-pinned before any
outcome is observed, and the manifest records those pins.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_containment as ec  # noqa: E402
from mumei_verify import REFUTATION, verify_text  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
VENDORED = REPO_ROOT / "proofs" / "replacement_recheck" / "vendored"
PROOFS_ROOT = REPO_ROOT / "proofs"
OUT_DIR = REPO_ROOT / "proofs" / "replacement_recheck"
TIMEOUT = 120

REQUIRED_VENDORED = (
    "replacement_fixture.json",
    "measurement_rows_derived.json",
    "llm_contract_benchmark.json",
)

# Anti-tamper integrity pin for the reference port tree — NOT outcome evidence.
# The count must be bumped with each corpus extension: the tree is the living
# benchmark input, and the invariant exists to catch missing/extra port pairs at
# execution time. 71 = original 213-case corpus; 72 = +PY05-D01 (FA extension);
# 73 = +PY06-D01 (conservation-violation extension, staged — admission pending
# the producer pipeline path, same sequencing as PY05-D01).
# 76 = +PY07-D01 (replay-acceptance, PL-B) +PY08-D01 (rounding-composition, PL-C)
# +TS04-D01 (multiplicative revision of ts-03-invoice-cli TS03-D09, extracted into measurement-only ts-04-invoice-discount) — all three staged, admission pending
# the producer pipeline path, same sequencing as PY05-D01/PY06-D01.
EXPECTED_PORT_PAIRS = 76
PRIMARY_COHORT_KEYS = frozenset({
    ("GO03-D06", 1), ("GO03-D06", 2), ("GO03-D06", 3),
    ("PY01-D10", 1), ("PY01-D10", 2),
    ("PY03-D03", 1), ("PY03-D03", 2), ("PY03-D03", 3),
    ("RS01-D04", 1), ("RS01-D04", 2), ("RS01-D04", 3),
    ("RS03-D02", 1), ("RS03-D02", 2), ("RS03-D02", 3),
    ("SOL01-D07", 1), ("SOL01-D07", 2), ("SOL01-D07", 3),
    ("SOL03-D08", 2), ("SOL03-D08", 3),
    ("TS01-D07", 3),
    ("TS03-D04", 1), ("TS03-D04", 2), ("TS03-D04", 3),
    ("TS03-D09", 1), ("TS03-D09", 2), ("TS03-D09", 3),
})
AUXILIARY_COHORT_KEYS = frozenset({
    ("PY01-D10", 3), ("SOL03-D08", 1), ("TS01-D07", 1), ("TS01-D07", 2),
})
CLASSIFICATION_FREEZE = {
    "schema": "mumei-demo.replacement-recheck-classification/v1",
    "false_acceptance_resolution": "baseline FA row AND post buggy refuted AND post fixed proven AND vacuity control pass",
    "over_strengthening_indicator": "post buggy refuted AND post fixed not proven",
    "regression": "baseline correct-behavior row whose post outcomes degrade",
    "not_established": "missing/no replacement, digest mismatch, solver operational failure, control failure, or neither-FA-nor-correct baseline; never hidden from the denominator",
}

NEVER_ESTABLISHED = (
    "live defect detection — reference ports are hand-written with knowledge of the defects",
    "original-language implementation correctness — only the reference port bodies are checked",
    "specification adequacy — mathematical verification cannot establish a spec says the right thing",
    "approval", "semantic equivalence",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_vendored(problems: list[str]) -> dict | None:
    """Validate PINNED_SOURCE fail-closed, then load the vendored inputs."""
    pin_path = VENDORED / "PINNED_SOURCE.json"
    if not pin_path.is_file():
        problems.append("PINNED_SOURCE.json missing — no evidence of which producer bytes were consumed")
        return None
    try:
        pin = json.loads(pin_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        problems.append("PINNED_SOURCE.json is not parseable — vendoring evidence broken")
        return None
    if pin.get("schema") != "mumei-demo.replacement-recheck-pin/v0":
        problems.append("PINNED_SOURCE schema mismatch")
    if pin.get("producer_repo") != "mumei-lang/mumei-agent":
        problems.append("producer_repo mismatch — inputs must come from mumei-lang/mumei-agent")
    commit = pin.get("producer_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        problems.append("producer_commit missing or malformed")
    files = pin.get("files")
    if not isinstance(files, list):
        problems.append("PINNED_SOURCE files list missing")
        return None
    seen: set[str] = set()
    recorded: dict[str, str] = {}
    for entry in files:
        if not isinstance(entry, dict):
            problems.append("PINNED_SOURCE malformed entry")
            continue
        path = entry.get("path")
        if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/"):
            problems.append(f"PINNED_SOURCE unsafe path {str(path)[:60]!r}")
            continue
        if path in seen:
            problems.append(f"PINNED_SOURCE duplicate path {path}")
            continue
        seen.add(path)
        recorded[path] = entry
    for name in REQUIRED_VENDORED:
        if name not in recorded:
            problems.append(f"required vendored input {name} missing from PINNED_SOURCE")
    actual = {
        str(p.relative_to(VENDORED))
        for p in VENDORED.rglob("*") if p.is_file() and p.name != "PINNED_SOURCE.json"
    }
    extra = sorted(actual - set(recorded))
    if extra:
        problems.append(f"unpinned vendored files present — fail closed: {extra[:3]}")
    inputs: dict[str, object] = {}
    for name in REQUIRED_VENDORED:
        if name not in recorded:
            continue
        target = VENDORED / name
        if not target.is_file():
            problems.append(f"vendored input missing on disk: {name}")
            continue
        digest = recorded[name].get("sha256") or ""
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            problems.append(f"PINNED_SOURCE digest malformed for {name}")
            continue
        if sha256_file(target) != digest:
            problems.append(f"digest mismatch for {name} — vendored bytes are not the pinned producer bytes")
            continue
        try:
            inputs[name] = json.loads(target.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            problems.append(f"vendored input {name} not parseable")
    if problems:
        return None
    inputs["_producer_commit"] = commit
    inputs["_vendored_pins"] = {
        name: {
            "sha256": recorded[name].get("sha256"),
            "bytes": recorded[name].get("bytes"),
        }
        for name in sorted(REQUIRED_VENDORED)
    }
    return inputs


def find_port(case_id: str) -> Path | None:
    hits = sorted(PROOFS_ROOT.rglob(f"{case_id}/fixed.mm"))
    return hits[0].parent if hits else None


def before_body(text: str) -> str | None:
    index = text.find("body:")
    return text[:index] if index >= 0 else None


def validate_reference_port_pairs() -> list[str]:
    """Re-check the pre-registered port invariant at execution time.

    In every reference pair, everything before ``body:`` (prelude, structs,
    signature and contract header) must be byte-identical. The measurement is
    invalid if the implementation pair is not one substitutable contract surface.
    """
    problems: list[str] = []
    fixed_files = sorted(PROOFS_ROOT.rglob("fixed.mm"))
    if len(fixed_files) != EXPECTED_PORT_PAIRS:
        problems.append(f"reference port pair count must be exactly {EXPECTED_PORT_PAIRS}, got {len(fixed_files)}")
    for fixed_path in fixed_files:
        buggy_path = fixed_path.with_name("buggy.mm")
        label = str(fixed_path.parent.relative_to(REPO_ROOT))
        if not buggy_path.is_file():
            problems.append(f"{label}: buggy.mm missing")
            continue
        buggy_text = buggy_path.read_text(encoding="utf-8")
        fixed_text = fixed_path.read_text(encoding="utf-8")
        buggy_head = before_body(buggy_text)
        fixed_head = before_body(fixed_text)
        if buggy_head is None or fixed_head is None:
            problems.append(f"{label}: unparsable port body boundary")
        elif buggy_head != fixed_head:
            problems.append(f"{label}: prelude/struct/header differ between buggy and fixed ports")
    return problems


def clause_neutral_text(text: str) -> str:
    """Remove only requires/ensures clause content for byte-invariance checking.

    Multi-line aware (continuation lines never end with `;`): for single-line
    clauses byte-identical to the previous single-line regex — a strict superset."""
    text = re.sub(r"^(\s*requires:\s*).*?;\s*$", r"\g<1>__CLAUSE__;", text, flags=re.M | re.S)
    return re.sub(r"^(\s*ensures:\s*).*?;\s*$", r"\g<1>__CLAUSE__;", text, flags=re.M | re.S)


def substitution_preserves_invariants(original: str, rendered: str) -> bool:
    return (
        clause_neutral_text(original) == clause_neutral_text(rendered)
        and original.split("body:", 1)[1] == rendered.split("body:", 1)[1]
    )


def normalized_struct(text: str) -> str:
    return " ".join(text.split())


def substitute_contract(port_text: str, atom: str, requires: str, ensures: str) -> tuple[str, str] | None:
    """Substitute only the requires/ensures clause lines inside the pinned header.

    Returns (rendered_text, substituted_header). Everything outside the two
    clause lines — prelude, struct definitions, signature, body — stays
    byte-identical, enforced by construction and re-verified by the caller.
    """
    m = re.search(rf"^(?:trusted\s+)?atom\s+{re.escape(atom)}\s*\(", port_text, re.M)
    if not m:
        return None
    b = port_text.find("body:", m.start())
    if b < 0:
        return None
    header = port_text[m.start():b]
    # Multi-line aware: a clause may wrap across lines (continuation lines never
    # end with `;`), so the non-greedy match stops at the first `;` at a line end.
    # For single-line clauses byte-identical to the previous single-line regex —
    # a strict superset.
    req_m = re.search(r"^(\s*requires:\s*)(.*?);\s*$", header, re.M | re.S)
    ens_m = re.search(r"^(\s*ensures:\s*)(.*?);\s*$", header, re.M | re.S)
    if not req_m or not ens_m:
        return None
    new_header = (
        header[:req_m.start(2)] + requires + header[req_m.end(2):ens_m.start(2)] + ensures + header[ens_m.end(2):]
        if req_m.end(2) <= ens_m.start(2)
        else None
    )
    if new_header is None:
        return None
    return port_text[:m.start()] + new_header + port_text[b:], new_header


def check_compatibility(port_text: str, atom_name: str, params: list, struct_defs: list) -> list[str]:
    """Fail-closed name/params/struct compatibility of replacement atom vs port header."""
    problems = []
    m = re.search(r"^(?:trusted\s+)?atom\s+(\w+)\s*\(([^)]*)\)", port_text, re.M)
    if not m:
        return ["reference port has no parseable atom signature"]
    if m.group(1) != atom_name:
        problems.append(f"atom name mismatch: replacement {atom_name!r} vs port {m.group(1)!r}")
    sig_params = [
        tuple(part.strip() for part in p.split(":", 1))
        for p in m.group(2).split(",") if p.strip()
    ]
    rep_params = [
        (p.get("name"), p.get("type"))
        for p in params or [] if isinstance(p, dict)
    ]
    if sig_params != rep_params:
        problems.append(f"params mismatch: replacement {rep_params} vs port {sig_params}")
    port_structs = sorted(
        normalized_struct(match.group(0))
        for match in re.finditer(r"^struct\s+\w+\s*\{.*?\}", port_text, re.S | re.M)
    )
    replacement_structs = sorted(
        normalized_struct(struct)
        for struct in struct_defs or [] if isinstance(struct, str) and struct.strip()
    )
    if replacement_structs != port_structs:
        problems.append("struct definitions mismatch: replacement structs must match the reference port exactly")
    return problems


def binary_provenance(mumei_bin: str, source_commit: str | None) -> tuple[dict, str | None]:
    """Binary identity for the evidence manifest. The source commit is never
    post-hoc inferred: it must be an explicit declaration by the operator who
    built the binary, recorded as such. Absence is a fail-closed integrity
    problem, not a silent omission."""
    sha = sha256_file(Path(mumei_bin))
    try:
        proc = subprocess.run([mumei_bin, "--version"], capture_output=True, text=True, timeout=10)
        version = proc.stdout.strip() or proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired):
        version = "unknown"
    if not (isinstance(source_commit, str) and re.fullmatch(r"[0-9a-f]{40}", source_commit or "")):
        return {"sha256": sha, "version": version}, (
            "mumei binary source commit not established — pass --mumei-source-commit with the exact commit "
            "the binary was built from; post-hoc inference is never acceptable"
        )
    return {
        "sha256": sha,
        "version": version,
        "source_commit": source_commit,
        "commit_basis": "operator-declared build-time input — the binary was built from this exact commit; never post-hoc inferred",
    }, None


def demo_source_commit() -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    commit = proc.stdout.strip()
    return commit if re.fullmatch(r"[0-9a-f]{40}", commit) else None


def measure(mumei_bin: str, rows_scope: str = "primary", source_commit: str | None = None) -> dict:
    problems: list[str] = []
    inputs = load_vendored(problems)
    if inputs is None:
        return {"measurement_integrity": "fail", "problems": problems}

    fixture = inputs["replacement_fixture.json"]
    derived = inputs["measurement_rows_derived.json"]
    benchmark = inputs["llm_contract_benchmark.json"]
    replacements = {(r.get("id"), r.get("run")): r for r in fixture.get("replacements") or []}
    drows = derived if isinstance(derived, list) else derived.get("rows") or []
    row_meta = {(r.get("id"), r.get("run")): r for r in drows if isinstance(r, dict)}
    bench_rows = {(c.get("id"), c.get("run")): c for c in benchmark.get("cases") or []}

    expected_keys = PRIMARY_COHORT_KEYS if rows_scope == "primary" else AUXILIARY_COHORT_KEYS
    cohort_keys = sorted(expected_keys)
    scope_label = "primary" if rows_scope == "primary" else "auxiliary"
    pre_problems = []
    unknown_replacement_keys = set(replacements) - (PRIMARY_COHORT_KEYS | AUXILIARY_COHORT_KEYS)
    if unknown_replacement_keys:
        pre_problems.append("replacement fixture contains keys outside the frozen 30-entry cohort envelope")
    all_cohort_keys = PRIMARY_COHORT_KEYS | AUXILIARY_COHORT_KEYS
    justified_keys = {key for key in all_cohort_keys if bool((row_meta.get(key) or {}).get("iteration_justified"))}
    if justified_keys != PRIMARY_COHORT_KEYS:
        pre_problems.append("iteration-justified metadata diverges from the frozen 26-row primary cohort denominator")
    if all_cohort_keys - justified_keys != AUXILIARY_COHORT_KEYS:
        pre_problems.append("unused replacement entries diverge from the frozen 4-row auxiliary cohort")
    pre_problems.extend(validate_reference_port_pairs())

    # pre-registration: pins recorded BEFORE any outcome is observed
    bin_prov, bin_problem = binary_provenance(mumei_bin, source_commit)
    demo_commit = demo_source_commit()
    if demo_commit is None:
        pre_problems.append("mumei-demo commit not established — consumption manifest is incomplete")
    pins: dict[str, object] = {
        "mumei_binary": bin_prov,
        "mumei_demo_commit": demo_commit,
        "vendored_inputs": inputs["_vendored_pins"],
        "port_digest_basis": {
            "fixed_mm": "benchmark fixture pre-registered reference_fixed_mm_sha256 cross-check",
            "buggy_mm": "consumption-time pin only — not pre-registered in the upstream evidence chain",
        },
        "ports": {},
    }
    if bin_problem:
        pre_commit_problems = [bin_problem]
    else:
        pre_commit_problems = []
    row_results = []

    def row_not_established(key: tuple[str, int], bench: dict, reason: str) -> dict:
        cid, run = key
        meta = row_meta.get(key) or {}
        return {
            "id": cid,
            "run": run,
            "baseline_buggy_outcome_verbatim": bench.get("buggy_outcome"),
            "baseline_fixed_outcome_verbatim": bench.get("fixed_outcome"),
            "baseline_is_false_acceptance": bool(meta.get("is_false_acceptance")),
            "baseline_is_correct_behavior": bool(meta.get("is_correct_behavior")),
            "post_replacement_buggy_outcome": "not_executed",
            "post_replacement_fixed_outcome": "not_executed",
            "vacuity_control_passed": False,
            "classification": "not_established",
            "classification_reason": reason,
        }

    prepared = []
    for key in cohort_keys:
        cid, run = key
        rep = replacements.get(key)
        missing_replacement = rep is None or not (rep.get("atoms") or [])
        atom = ((rep or {}).get("atoms") or [{}])[0]
        port_dir = find_port(cid)
        if port_dir is None:
            pre_problems.append(f"{cid} run{run}: reference port missing")
            continue
        buggy_path, fixed_path = port_dir / "buggy.mm", port_dir / "fixed.mm"
        if not buggy_path.is_file() or not fixed_path.is_file():
            pre_problems.append(f"{cid} run{run}: port file missing")
            continue
        pins["ports"][f"{cid}/run{run}"] = {
            "buggy_mm_sha256": sha256_file(buggy_path),
            "fixed_mm_sha256": sha256_file(fixed_path),
            "port_path": str(port_dir.relative_to(REPO_ROOT)),
        }
        bench = bench_rows.get(key) or {}
        fixed_pin = bench.get("reference_fixed_mm_sha256")
        if not re.fullmatch(r"[0-9a-f]{64}", fixed_pin or ""):
            row_results.append(row_not_established(
                key, bench, "benchmark fixed-port pin missing or malformed — digest chain not established"
            ))
            continue
        if fixed_pin != pins["ports"][f"{cid}/run{run}"]["fixed_mm_sha256"]:
            row_results.append(row_not_established(
                key, bench, "fixed port digest mismatch — benchmark pin chain not established"
            ))
            continue
        if missing_replacement:
            row_results.append(row_not_established(
                key, bench, "missing replacement for frozen cohort key — never hidden from the denominator"
            ))
            continue
        compat = check_compatibility(
            fixed_path.read_text(encoding="utf-8"), atom.get("name"), atom.get("params"), atom.get("struct_defs")
        )
        if compat:
            pre_problems.append(f"{cid} run{run}: compatibility fail-closed: {compat[0]}")
            continue
        prepared.append((key, rep, atom, port_dir, bench))
    if rows_scope == "primary" and len(prepared) + len(row_results) != 26:
        pre_problems.append(
            f"pre-registered denominator violated: primary cohort must be exactly 26 iteration-justified rows, got {len(prepared) + len(row_results)}"
        )
    if pre_problems:
        return {"measurement_integrity": "fail", "problems": problems + pre_commit_problems + pre_problems, "pins": pins}

    # verification phase — outcomes observed only after every pin is recorded
    for key, rep, atom, port_dir, bench in prepared:
        cid, run = key
        buggy_text = (port_dir / "buggy.mm").read_text(encoding="utf-8")
        fixed_text = (port_dir / "fixed.mm").read_text(encoding="utf-8")
        requires, ensures = atom.get("requires") or "", atom.get("ensures") or ""
        rendered = {}
        integrity_fail = None
        for variant, text in (("buggy", buggy_text), ("fixed", fixed_text)):
            out = substitute_contract(text, atom.get("name"), requires, ensures)
            if out is None:
                integrity_fail = f"{cid} run{run}: contract substitution failed for {variant} — header structure unparsable"
                break
            rendered_text, _header = out
            if not substitution_preserves_invariants(text, rendered_text):
                integrity_fail = f"{cid} run{run}: substitution altered bytes outside requires/ensures for {variant}"
                break
            rendered[variant] = rendered_text
        if integrity_fail:
            row_results.append(row_not_established(key, bench, integrity_fail))
            continue

        vacuity_control_text = re.sub(
            r"^(\s*ensures:\s*).*;\s*$", r"\g<1>false;", rendered["fixed"], count=1, flags=re.M
        )
        # vacuity control must differ from the rendered fixed only in the ensures line
        control = verify_text(mumei_bin, vacuity_control_text, TIMEOUT)
        buggy_res = verify_text(mumei_bin, rendered["buggy"], TIMEOUT)
        fixed_res = verify_text(mumei_bin, rendered["fixed"], TIMEOUT)
        # production vacuity semantics, verbatim from run_contract_bench.vacuity_result: mumei may
        # reject `ensures: false` up front as a spec contradiction, but that rejection alone would
        # also occur for an unsatisfiable requires — it counts only when the buggy port is refuted,
        # because a buggy refutation witnesses that some input satisfies the requires clause.
        contradiction = control["status"] == "failed" and control["diagnostics"] and all(
            "Spec contradiction" in d["message"] or REFUTATION.search(d["message"]) for d in control["diagnostics"]
        )
        vacuity_passed = control["outcome"] == "refuted" or (contradiction and buggy_res["outcome"] == "refuted")

        meta = row_meta.get(key) or {}
        baseline_fa = bool(meta.get("is_false_acceptance"))
        baseline_correct = bool(meta.get("is_correct_behavior"))
        po_buggy, po_fixed = buggy_res["outcome"], fixed_res["outcome"]

        classification = None
        solver_operational_failure = any(
            res.get("failure_kind") in ("environment_failure", "budget_exhausted")
            for res in (control, buggy_res, fixed_res)
        )
        if solver_operational_failure:
            classification, reason = "not_established", "solver operational failure — no implementation evidence was established"
        elif not vacuity_passed:
            classification, reason = "not_established", "vacuity control failure — requires satisfiability unwitnessed, the contract cannot support any outcome claim"
        elif baseline_fa and po_buggy == "refuted" and po_fixed == "proven":
            classification, reason = "false_acceptance_resolution", "strict: buggy refuted, fixed proven, vacuity control passed"
        elif baseline_fa and po_buggy == "refuted":
            classification, reason = "over_strengthening_indicator", "buggy refuted but fixed not proven — never counted as resolution"
        elif baseline_correct and (po_buggy != "refuted" or po_fixed != "proven"):
            classification, reason = "regression", "baseline correct-behavior row degraded under the replacement contract"
        elif baseline_correct:
            classification, reason = "correct_behavior_retained", "separation power retained on a correct baseline row"
        elif baseline_fa:
            classification, reason = "not_resolved", "false acceptance not resolved under the replacement contract"
        else:
            classification, reason = "not_established", "baseline row is neither false-acceptance nor correct-behavior"

        row_results.append({
            "id": cid,
            "run": run,
            "baseline_buggy_outcome_verbatim": bench.get("buggy_outcome"),
            "baseline_fixed_outcome_verbatim": bench.get("fixed_outcome"),
            "baseline_is_false_acceptance": baseline_fa,
            "baseline_is_correct_behavior": baseline_correct,
            "post_replacement_buggy_outcome": po_buggy,
            "post_replacement_fixed_outcome": po_fixed,
            "vacuity_control_passed": vacuity_passed,
            "solver_failure_kinds": {
                "vacuity_control": control.get("failure_kind"),
                "buggy": buggy_res.get("failure_kind"),
                "fixed": fixed_res.get("failure_kind"),
            },
            "rendered_buggy_sha256": sha256_bytes(rendered["buggy"].encode()),
            "rendered_fixed_sha256": sha256_bytes(rendered["fixed"].encode()),
            "classification": classification,
            "classification_reason": reason,
        })

    agg = {
        "cohort": scope_label,
        "rows_measured": len(row_results),
        "false_acceptance_resolution": sum(1 for r in row_results if r["classification"] == "false_acceptance_resolution"),
        "over_strengthening_indicator": sum(1 for r in row_results if r["classification"] == "over_strengthening_indicator"),
        "regression": sum(1 for r in row_results if r["classification"] == "regression"),
        "correct_behavior_retained": sum(1 for r in row_results if r["classification"] == "correct_behavior_retained"),
        "not_resolved": sum(1 for r in row_results if r["classification"] == "not_resolved"),
        "not_established": sum(1 for r in row_results if r["classification"] == "not_established"),
        "baseline_fa_rows": sum(1 for r in row_results if r["baseline_is_false_acceptance"]),
        "baseline_correct_rows": sum(1 for r in row_results if r["baseline_is_correct_behavior"]),
    }
    integrity = "fail" if pre_commit_problems else "pass"
    return {
        "schema": "mumei-demo.replacement-implementation-recheck/v0",
        "measurement_integrity": integrity,
        "problems": pre_commit_problems,
        "status_meaning": (
            "measurement_integrity is integrity of the measurement pipeline only — pre-registered pins "
            "recorded, denominators frozen, inputs digest-bound. It is never a semantic outcome claim: "
            "a pass does not mean any false acceptance was resolved."
        ),
        "producer_commit_consumed": inputs["_producer_commit"],
        "classification_freeze": CLASSIFICATION_FREEZE,
        "frozen_cohort_keys": {
            "primary": sorted(f"{cid}/run{run}" for cid, run in PRIMARY_COHORT_KEYS),
            "auxiliary": sorted(f"{cid}/run{run}" for cid, run in AUXILIARY_COHORT_KEYS),
        },
        "pins": pins,
        "aggregation": agg,
        "rows": row_results,
        "boundary": (
            "results measure contract separation power on hand-written reference implementations only — "
            "never live defect detection, original-language implementation correctness, specification "
            "adequacy, approval, or semantic equivalence"
        ),
        "never_established": list(NEVER_ESTABLISHED),
    }



def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", default=str(REPO_ROOT.parent / "mumei" / "target" / "release" / "mumei"))
    parser.add_argument("--mumei-source-commit", default=None,
                        help="exact 40-hex commit the binary was built from — required for integrity pass; never post-hoc inferred")
    parser.add_argument("--out", type=Path, default=OUT_DIR / "measurement_report.json")
    parser.add_argument("--scope", choices=["primary", "auxiliary"], default="primary")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    report = measure(args.mumei_bin, args.scope, args.mumei_source_commit)
    ec.write_bytes_once_or_identical(args.out, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    agg = report.get("aggregation") or {}
    if report["measurement_integrity"] != "pass":
        print("measurement integrity failure:")
        for p in report.get("problems", [])[:10]:
            print(f"  - {p}")
        return 1
    print(f"cohort {agg['cohort']}: {agg['rows_measured']} rows — "
          f"resolution {agg['false_acceptance_resolution']}/{agg['baseline_fa_rows']} FA, "
          f"regression {agg['regression']}/{agg['baseline_correct_rows']} correct, "
          f"over-strengthening {agg['over_strengthening_indicator']}, not_established {agg['not_established']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
