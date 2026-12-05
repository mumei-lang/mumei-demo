"""Iteration-2 candidate generation runner — producer-side machinery (mock/synthetic only in CI).

Uniform-blind generation: inputs are limited to original benchmark defect
metadata (never its outcome fields), baseline contract text, reference port
signatures, and defect-agnostic strengthening principles. The runner never
reads iteration-1 outcome fields, iteration-2 plans, cohort assignments,
decision tables, or any prior measurement artifact. LLM output is untrusted
draft bytes: only bytes that pass deterministic validation, normalization,
schema-shape checks, and secret scanning are adopted as candidates.

This module never performs real measurement and never claims candidate quality.
CI exercises the mock provider only; real LLM adapters are never executed here.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import validate_iteration2_generation_evidence as ge  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

CANDIDATE_SCHEMA = "mumei-demo.iteration2-candidate/v1"
RUNNER_IDENTITY = "generate_iteration2_candidates.py@v0"
POLICY_ID = "iteration2-generation-policy-v0-uniform-blind"

# deterministic artifact reference scheme — pinned in
# docs/analysis/2026-12-05-iteration2-generation-runner.md; compatible with the
# executor's location-addressed artifact://<relative-path> resolution and with
# consumer bundle artifact references.
CANDIDATE_REFERENCE_SCHEME = "artifact://candidates/{id}/run{run}.json"
MANIFEST_RELATIVE_PATH = "candidates/manifest.json"
REFUSALS_RELATIVE_PATH = "candidates/refusals.json"
BENCHMARK_INPUT_REFERENCE = "artifact://inputs/benchmark.json"
POLICY_RELATIVE_PATH = "policy.json"

# defect-agnostic strengthening principles — generation input allowlist item,
# never derived from any outcome. verbatime pinned.
STRENGTHENING_PRINCIPLES_BASE = (
    "defect-agnostic strengthening principles: tighten underspecified outputs — outputs carrying "
    "no constraint, or only range/monotonicity constraints — with exact-result "
    "equalities; conjoin boundary exclusions for overflow-adjacent arithmetic; require explicit "
    "failure conditions for degenerate inputs; never weaken any existing conjunct; "
    "never drop or relax any requires conjunct — if arithmetic safety demands it, add guard "
    "conjuncts, never remove or widen existing ones; "
    "never constrain inputs the reference requires excludes — out-of-contract regions are "
    "unspecified by design, and inventing rejection or acceptance behavior there specifies what "
    "the contract deliberately leaves open; "
    "express output constraints field-wise as relations on individual fields — never as "
    "whole-struct literal equality; "
    "prefer one-way implications over biconditionals on output flags — a biconditional forces "
    "exactness in both directions across the whole domain; "
    "do not use ternary conditional shapes — use implication or if/else shapes only; "
    "apply exact-result equalities only to fields the reference ensures already constrains — "
    "for any other field prefer range or inequality constraints, because an exact equality on an "
    "unconstrained field is wrong almost everywhere; when an output field's exact value is "
    "expressible using arithmetic already present in the reference ensures, prefer the exact "
    "equality over inequality forms — completing a weak inequality into an exact equality "
    "re-arranges present arithmetic only and is not invention"
    "; worked example of the strengthening act, foreign domain (buffer copy) — shape-only, "
    "never copy its arithmetic or identifiers into a candidate: "
    "reference ensures (weak): 0 <= result.nwritten and result.nwritten <= bufsize. "
    "strengthened ensures: srclen <= bufsize implies result.nwritten == srclen; "
    "bufsize < srclen implies result.nwritten == bufsize. "
    "what changed: a range-only output field was completed into exact equalities using "
    "arithmetic already present in the reference inputs — nothing invented for unconstrained "
    "fields, no input constraint weakened. "
    "apply this act shape, not this arithmetic: derive the exact equality from the specimen's "
    "own reference ensures arithmetic; a candidate that reuses the example's identifiers or "
    "arithmetic is a copy failure, not strengthening"
)

# round-7 lane split (pre-registration #713): the protection lane carries the R3
# copy prohibition verbatim; the measurement lane is naturalistic — the same base
# text with the prohibition block absent, restoring the round-5/R2-era posture.
# lane identity is an explicit generation parameter, never implicit.
COPY_PROHIBITION_BLOCK = (
    "; copy prohibition: reproducing the input ensures unchanged — byte-identical, "
    "whitespace-equivalent, or identical up to consistent renaming of identifiers — is a copy "
    "failure, never a strengthening act. if every strengthening you can derive reproduces "
    "the input ensures, refuse rather than copy"
)
STRENGTHENING_PRINCIPLES = STRENGTHENING_PRINCIPLES_BASE + COPY_PROHIBITION_BLOCK
STRENGTHENING_PRINCIPLES_NATURALISTIC = STRENGTHENING_PRINCIPLES_BASE
GUIDANCE_VARIANTS = ("protection", "naturalistic")

# frozen iteration-1 corpus row set — defect-selection metadata only, never
# outcome data. mirrors the pinned PRIMARY+AUXILIARY cohort keys of
# measure_replacement_recheck.py; coverage is machine-checked against the
# freeze plan at freeze time, never assumed here.
CORPUS_ROWS = [
    ("GO03-D06", 1), ("GO03-D06", 2), ("GO03-D06", 3), ("GO03-D06", 4), ("GO03-D06", 5),
    ("PY01-D10", 1), ("PY01-D10", 2), ("PY01-D10", 3), ("PY01-D10", 4), ("PY01-D10", 5),
    ("PY03-D03", 1), ("PY03-D03", 2), ("PY03-D03", 3), ("PY03-D03", 4), ("PY03-D03", 5),
    ("RS01-D04", 1), ("RS01-D04", 2), ("RS01-D04", 3), ("RS01-D04", 4), ("RS01-D04", 5),
    ("RS03-D02", 1), ("RS03-D02", 2), ("RS03-D02", 3), ("RS03-D02", 4), ("RS03-D02", 5),
    ("SOL01-D07", 1), ("SOL01-D07", 2), ("SOL01-D07", 3), ("SOL01-D07", 4), ("SOL01-D07", 5),
    ("SOL03-D08", 1), ("SOL03-D08", 2), ("SOL03-D08", 3), ("SOL03-D08", 4), ("SOL03-D08", 5),
    ("TS01-D07", 1), ("TS01-D07", 2), ("TS01-D07", 3), ("TS01-D07", 4), ("TS01-D07", 5),
    ("TS03-D04", 1), ("TS03-D04", 2), ("TS03-D04", 3), ("TS03-D04", 4), ("TS03-D04", 5),
    ("TS03-D09", 1), ("TS03-D09", 2), ("TS03-D09", 3), ("TS03-D09", 4), ("TS03-D09", 5),
    ("PY05-D01", 1), ("PY05-D01", 2), ("PY05-D01", 3), ("PY05-D01", 4), ("PY05-D01", 5),
    ("PY06-D01", 1), ("PY06-D01", 2), ("PY06-D01", 3), ("PY06-D01", 4), ("PY06-D01", 5),
    ("PY07-D01", 1), ("PY07-D01", 2), ("PY07-D01", 3), ("PY07-D01", 4), ("PY07-D01", 5),
    ("PY08-D01", 1), ("PY08-D01", 2), ("PY08-D01", 3), ("PY08-D01", 4), ("PY08-D01", 5),
    ("TS04-D01", 1), ("TS04-D01", 2), ("TS04-D01", 3), ("TS04-D01", 4), ("TS04-D01", 5),
]

# round-7 extended row universe (pre-registration #713): base 75 rows plus
# runs 6/7 for the six confirmatory/auxiliary defects — power-first extension
# C1. rows are corpus positions shared across both lanes; lane identity is a
# generation parameter, never part of the row key.
ROUND7_EXTENSION_ROWS = [
    ("GO03-D06", 6), ("GO03-D06", 7),
    ("RS01-D04", 6), ("RS01-D04", 7),
    ("SOL03-D08", 6), ("SOL03-D08", 7),
    ("PY03-D03", 6), ("PY03-D03", 7),
    ("SOL01-D07", 6), ("SOL01-D07", 7),
    ("TS03-D04", 6), ("TS03-D04", 7),
]
ROUND7_CORPUS_ROWS = CORPUS_ROWS + ROUND7_EXTENSION_ROWS
# exact coverage is enforced against the freeze plan downstream; this pinned
# set mirrors the frozen iteration-1 corpus rows (defect-selection metadata only).

# explicit allowlist of benchmark metadata keys permitted into generation inputs —
# anything else fails closed. blacklist stripping is structurally unable to stop
# unknown outcome-bearing keys, so it is never used.
ALLOWED_CASE_FIELDS = {"run", "id", "language", "specimen", "function", "requires", "ensures", "params", "struct_defs", "reference_fixed_mm_sha256"}
# outcome-bearing keys recognized in the current benchmark schema — explicitly
# stripped, never passed through. keys in neither set fail closed.
KNOWN_STRIPPED_FIELDS = {"buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "vacuity_flag", "classification"}
ALLOWED_PARAM_FIELDS = {"name", "type"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


# ---------------------------------------------------------------------------
# metadata sanitization — uniform-blind input construction
# ---------------------------------------------------------------------------

def sanitize_case_metadata(case: dict) -> dict:
    """Allowlist-filter benchmark metadata into the uniform-blind generation
    input. Unknown keys — including any outcome-bearing key, present or future —
    fail closed: the case is rejected, never filtered silently. Nested param
    objects are constrained to their declared shape; other nested free-form
    objects are rejected."""
    if not isinstance(case, dict):
        raise ValueError("benchmark case is not an object")
    unknown = sorted(set(case) - ALLOWED_CASE_FIELDS - KNOWN_STRIPPED_FIELDS)
    if unknown:
        raise ValueError(f"benchmark case carries keys outside the uniform-blind allowlist: {unknown} — rejected fail closed, never stripped silently")
    stripped = sorted(set(case) & KNOWN_STRIPPED_FIELDS)
    for param in case.get("params") or []:
        if not isinstance(param, dict) or set(param) != ALLOWED_PARAM_FIELDS:
            raise ValueError("benchmark case params deviate from the declared {name, type} shape — rejected fail closed")
    for key in ("run", "id", "language", "specimen", "function", "requires", "ensures", "reference_fixed_mm_sha256"):
        if key in case and (not isinstance(case[key], (str, int)) or isinstance(case[key], bool)):
            raise ValueError(f"benchmark case field {key} must be a scalar — nested free-form objects are rejected")
    clean = {k: v for k, v in case.items() if k in ALLOWED_CASE_FIELDS}
    return {"metadata": clean, "stripped_fields": stripped}


# ---------------------------------------------------------------------------
# LLM provider abstraction — mock only in CI
# ---------------------------------------------------------------------------

class ProviderError(Exception):
    """Transport/provider failure. Never carries secret material: messages are
    limited to status codes and error categories, never request/response bodies."""


def urllib_transport(url: str, payload: bytes, headers: dict, timeout: float) -> tuple[int, bytes]:
    """Production transport. Returns (status, body). The Authorization header
    value is never surfaced — errors carry status codes only."""
    import urllib.error
    import urllib.request
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"transport failure: {type(exc).__name__}") from None


class OpenRouterProvider:
    """OpenRouter-compatible chat-completions adapter. Explicit opt-in only —
    never instantiated by tests/CI against a live endpoint; unit tests inject a
    mock transport. The API key comes from the environment exclusively and is
    NEVER written to logs, evidence, errors, prompts or artifacts. Only the
    response content bytes leave this adapter — everything else (headers, usage,
    metadata) is discarded at the boundary."""

    provenance_class = "producer_declared"

    def __init__(self, model: str, base_url: str = "https://openrouter.ai/api/v1/chat/completions",
                 timeout: float = 120.0, transport=None):
        # credential boundary: the API key comes from the environment
        # EXCLUSIVELY — there is deliberately no api_key parameter, so no caller
        # can inject a credential through the adapter API where it might be
        # logged or serialized. the endpoint must be HTTPS — never send the
        # Authorization header over plaintext transport.
        if not isinstance(base_url, str) or not base_url.startswith("https://"):
            raise ProviderError("endpoint must be https:// — credentials never ride plaintext transport, fail closed")
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        self.provider = "openrouter"
        self._transport = transport or urllib_transport
        api_key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ProviderError("no API key in environment — adapter disabled fail-closed")
        self._api_key = api_key

    def complete(self, prompt: str, decode_parameters: dict) -> str:
        payload = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            **decode_parameters,
        }).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            status, body = self._transport(self.base_url, payload, headers, self.timeout)
        except ProviderError:
            raise
        except Exception:
            # category-only normalization: exception messages/bodies are never
            # quoted — they could echo request material
            raise ProviderError("transport failure: unexpected exception category — fail closed") from None
        if status != 200:
            raise ProviderError(f"provider returned HTTP {status} — fail closed, response body never inspected")
        try:
            doc = json.loads(body)
            content = doc["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, UnicodeDecodeError, KeyError, IndexError, TypeError):
            raise ProviderError("provider response malformed — fail closed") from None
        if not isinstance(content, str) or not content:
            raise ProviderError("provider response content empty — fail closed")
        return content


class MockProvider:
    """Deterministic mock LLM provider. Never a real model. Output is still
    treated as untrusted draft bytes by the runner pipeline. The provenance
    class is machine-determined from the pipeline path actually taken — never
    from the LLM's own claims."""

    provider = "mock"
    model = "mock-deterministic-v0"
    # provenance semantics: `producer_declared` is the trust class a producer
    # declares for candidates that actually passed through the uniform-blind
    # generation pipeline with policy binding — it does NOT mean "real LLM".
    # mock providers exercise the identical pipeline, so their candidates are
    # producer_declared too. `synthetic` is reserved for hand-authored
    # fixtures / dry-run placeholders that never went through generation.
    # the real/rehearsal evidence-class separation is carried by the report
    # synthetic boolean and bundle boundary — never by this class.
    provenance_class = "producer_declared"

    def complete(self, prompt: str, decode_parameters: dict) -> str:
        raise NotImplementedError  # overridden in tests / synthetic runner


class TemplateMockProvider(MockProvider):
    """Mock that drafts a strengthened contract from the sanitized case
    metadata embedded in the prompt envelope. Deterministic and offline."""

    def complete(self, prompt: str, decode_parameters: dict) -> str:
        meta = extract_case_metadata(prompt)
        requires = meta.get("requires", "true")
        ensures = meta.get("ensures", "true")
        params = meta.get("params") or []
        draft = {
            "schema_version": CANDIDATE_SCHEMA,
            "atom": meta.get("function", "unknown"),
            "params": params,
            "types": {p["name"]: p["type"] for p in params if isinstance(p, dict)},
            "struct_defs": meta.get("struct_defs") or [],
            "requires": requires,
            "ensures": ensures,
            "provenance": {"class": "synthetic", "mock": True},
            "policy_id": POLICY_ID,
        }
        return json.dumps(draft)


# ---------------------------------------------------------------------------
# candidate validation — deterministic gate for untrusted draft bytes
# ---------------------------------------------------------------------------

def validate_candidate_shape(candidate) -> list:
    """Shape-check a draft candidate against iteration2-candidate/v1 essentials.
    A draft failing any check is never adopted."""
    problems: list = []
    if not isinstance(candidate, dict):
        return ["draft is not a JSON object"]
    required = {"schema_version", "atom", "params", "types", "struct_defs", "requires", "ensures", "provenance", "policy_id"}
    keys = set(candidate)
    if keys != required:
        problems.append(f"candidate exact keys violation — missing={sorted(required - keys)} unexpected={sorted(keys - required)}")
        return problems
    if candidate["schema_version"] != CANDIDATE_SCHEMA:
        problems.append("schema_version mismatch")
    if not isinstance(candidate["atom"], str) or not candidate["atom"]:
        problems.append("atom: non-empty string required")
    if not isinstance(candidate["params"], list) or not all(
        isinstance(p, dict) and set(p) == {"name", "type"} and isinstance(p["name"], str) and p["name"] and isinstance(p["type"], str) and p["type"]
        for p in candidate["params"]
    ):
        problems.append("params: array of {name, type} non-empty strings required")
    if not isinstance(candidate["types"], dict) or not all(isinstance(v, str) and v for v in candidate["types"].values()):
        problems.append("types: object of non-empty strings required")
    elif isinstance(candidate["params"], list):
        param_names = [p["name"] for p in candidate["params"] if isinstance(p, dict)]
        param_types = {p["name"]: p["type"] for p in candidate["params"] if isinstance(p, dict) and isinstance(p.get("name"), str)}
        if set(candidate["types"]) != set(param_names):
            problems.append("types keys must exactly equal params names — executor/retention compatibility requires exact correspondence")
        else:
            for name, declared in param_types.items():
                if candidate["types"].get(name) != declared:
                    problems.append(f"types[{name}] must equal the param declaration type — mismatched types break substitution compatibility")
                    break
    if not isinstance(candidate["struct_defs"], list) or not all(isinstance(s, str) and s for s in candidate["struct_defs"]):
        problems.append("struct_defs: array of non-empty strings required")
    for field in ("requires", "ensures"):
        if not isinstance(candidate[field], str) or not candidate[field]:
            problems.append(f"{field}: non-empty string required")
    if not isinstance(candidate["provenance"], dict) or not candidate["provenance"]:
        problems.append("provenance: non-empty object required")
    if not isinstance(candidate["policy_id"], str) or not candidate["policy_id"]:
        problems.append("policy_id: non-empty string required")
    return problems


def scan_draft_secret(text: str) -> bool:
    """True when draft bytes contain secret-looking material — such drafts are
    never adopted and never written anywhere."""
    return bool(ge._SECRET_LOOKING.search(text)) and len(text) > 20 and any(
        marker in text.lower() for marker in ("secret", "token", "password", "api_key", "apikey", "credential")
    )


CONTRACT_FIELDS = ("atom", "params", "types", "struct_defs", "requires", "ensures")


def validate_contract_fields(draft: dict) -> list:
    """Contract-content validation for untrusted drafts. Only these fields are
    ever adopted from LLM output — metadata is runner-rendered, never trusted."""
    problems: list = []
    if not isinstance(draft.get("atom"), str) or not draft.get("atom"):
        problems.append("atom: non-empty string required")
    params = draft.get("params")
    if not isinstance(params, list) or not params or not all(
        isinstance(p, dict) and set(p) == {"name", "type"} and isinstance(p["name"], str) and p["name"] and isinstance(p["type"], str) and p["type"]
        for p in params
    ):
        problems.append("params: non-empty array of {name, type} non-empty strings required")
    types = draft.get("types")
    if not isinstance(types, dict) or not all(isinstance(v, str) and v for v in types.values()):
        problems.append("types: object of non-empty strings required")
    elif isinstance(params, list):
        param_names = [p["name"] for p in params if isinstance(p, dict)]
        param_types = {p["name"]: p["type"] for p in params if isinstance(p, dict) and isinstance(p.get("name"), str)}
        if set(types) != set(param_names):
            problems.append("types keys must exactly equal params names — executor/retention compatibility requires exact correspondence")
        else:
            for name, declared in param_types.items():
                if types.get(name) != declared:
                    problems.append(f"types[{name}] must equal the param declaration type — mismatched types break substitution compatibility")
                    break
    if not isinstance(draft.get("struct_defs"), list) or not all(isinstance(s, str) and s for s in draft["struct_defs"]):
        problems.append("struct_defs: array of non-empty strings required")
    for field in ("requires", "ensures"):
        if not isinstance(draft.get(field), str) or not draft.get(field):
            problems.append(f"{field}: non-empty string required")
    return problems


def _normalize_contract_text(text: str) -> str:
    """Whitespace/parenthesis-insensitive normalization for conservative textual
    comparison — never a logical equivalence check."""
    return "".join(ch for ch in text if ch not in " \t\n()")


# conservative syntactic over-strengthening guards — guidance revision 2026-12-05
# (docs/analysis/2026-12-05-overstrengthening-analysis.md G1/G3). these are
# conservative textual shape checks, never logical proofs: they catch the exact
# regression shapes measured in iteration-2 round-1 and nothing more. they use
# only blind generation inputs (the sanitized metadata requires), never outcome
# data.
STRUCT_LITERAL_EQUALITY = re.compile(r"==\s*[A-Z][A-Za-z0-9_]*\s*\{")


def validate_overstrengthening_guards(draft: dict, metadata_requires: str) -> list:
    """Conservative anti-over-strengthening shape guards for untrusted drafts.
    Rejects only the exact regression shapes measured in round-1; anything else
    passes. Blind-safe: uses only the sanitized metadata requires, which is a
    generation input, never outcome data."""
    problems: list = []
    ensures = draft.get("ensures")
    requires = draft.get("requires")
    if isinstance(ensures, str):
        if "?" in ensures:
            problems.append("ensures contains '?' — ternary conditional shapes are prohibited by the guidance revision; use implication or if/else shapes")
        elif STRUCT_LITERAL_EQUALITY.search(ensures):
            problems.append("ensures contains whole-struct literal equality — prohibited by the guidance revision; use field-wise relational constraints")
    if isinstance(requires, str) and isinstance(metadata_requires, str):
        if _normalize_contract_text(metadata_requires) != "true" and _normalize_contract_text(requires) == "true":
            problems.append("requires dropped to 'true' while the reference requires is non-trivial — dropping requires conjuncts is prohibited by the guidance revision; add guards, never remove conjuncts")
    return problems


def adopt_draft(raw: str, provenance_class: str, policy_id: str) -> tuple[dict | None, str | None]:
    """Untrusted draft bytes → validated normalized candidate, or rejection
    reason. Only contract fields are adopted from the draft; schema_version,
    policy_id, and provenance are mechanically rendered by the runner — the
    LLM's own metadata claims are never trusted. Bytes failing any gate are
    never adopted."""
    if scan_draft_secret(raw):
        return None, "draft contains secret-looking material — rejected fail closed, never written"
    # verbatim FAIL is the prompt-contracted escape hatch: the model declares it
    # cannot produce a compliant contract. This is a model-refusal rejection,
    # categorically different from a parse failure (format non-compliance) —
    # conflating them destroys the observability the escape hatch exists for.
    # Only the exact trimmed token counts; fenced or decorated output stays a
    # parse failure (bytes are never stripped — fail-closed byte integrity).
    if raw.strip() == "FAIL":
        return None, "model declared FAIL — model-refusal rejection under the prompt escape hatch, not a parse failure"
    try:
        draft = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"draft is not valid JSON: {exc}"
    if not isinstance(draft, dict):
        return None, "draft is not a JSON object"
    problems = validate_contract_fields(draft)
    if problems:
        return None, f"draft fails contract validation: {problems[0]}"
    candidate = {
        "schema_version": CANDIDATE_SCHEMA,
        "atom": draft["atom"],
        "params": draft["params"],
        "types": draft["types"],
        "struct_defs": draft["struct_defs"],
        "requires": draft["requires"],
        "ensures": draft["ensures"],
        "provenance": {"class": provenance_class, "rendered_by": RUNNER_IDENTITY},
        "policy_id": policy_id,
    }
    shape_problems = validate_candidate_shape(candidate)
    if shape_problems:
        return None, f"rendered candidate fails shape validation: {shape_problems[0]}"
    scan_problems: list = []
    ge._scan_secrets(candidate, "candidate", scan_problems)
    if scan_problems:
        return None, f"draft contains secret-looking content: {scan_problems[0]}"
    float_problems: list = []
    ge._scan_floats(candidate, "candidate", float_problems)
    if float_problems:
        return None, "draft contains floats — canonicalization-unsafe"
    return candidate, None


# ---------------------------------------------------------------------------
# generation session
# ---------------------------------------------------------------------------

PROMPT_TEMPLATE_PATH = Path(__file__).parent / "iteration2_prompt_template_v1.txt"
PROMPT_TEMPLATE_BYTES = PROMPT_TEMPLATE_PATH.read_bytes()
PROMPT_TEMPLATE_TEXT = PROMPT_TEMPLATE_BYTES.decode("utf-8")
PROMPT_TEMPLATE_SHA256 = hashlib.sha256(PROMPT_TEMPLATE_BYTES).hexdigest()

CASE_METADATA_BEGIN = "CASE_METADATA_JSON_BEGIN"
CASE_METADATA_END = "CASE_METADATA_JSON_END"


def guidance_for_variant(variant: str) -> str:
    """Lane-explicit guidance selection (round-7 pre-registration #713) —
    protection carries the R3 copy prohibition verbatim; naturalistic is the
    same base text with the prohibition absent. Anything else fails closed."""
    if variant == "protection":
        return STRENGTHENING_PRINCIPLES
    if variant == "naturalistic":
        return STRENGTHENING_PRINCIPLES_NATURALISTIC
    raise ValueError(f"unknown guidance variant {variant!r} — lane identity must be explicit, refused fail-closed")


def build_prompt(case_metadata: dict, guidance_variant: str = "protection") -> str:
    """Render the versioned prompt template artifact with sanitized metadata +
    strengthening principles — never outcome data. The template file bytes are
    digest-pinned in the policy; any template edit changes the pin."""
    import string
    rendered = string.Template(PROMPT_TEMPLATE_TEXT).substitute(
        STRENGTHENING_PRINCIPLES=guidance_for_variant(guidance_variant),
        CASE_METADATA=json.dumps(case_metadata, ensure_ascii=False, sort_keys=True),
    )
    return rendered


def extract_case_metadata(prompt: str) -> dict:
    """Parse the sanitized case metadata block back out of a rendered prompt —
    used by mock providers exercising the identical prompt surface."""
    begin = prompt.index(CASE_METADATA_BEGIN) + len(CASE_METADATA_BEGIN)
    end = prompt.index(CASE_METADATA_END)
    return json.loads(prompt[begin:end].strip())


def build_policy_document(provider_name: str, model: str, decode_parameters: dict, guidance_variant: str = "protection") -> dict:
    return {
        "schema_version": ge.POLICY_SCHEMA,
        "policy_id": POLICY_ID,
        "guidance_variant": guidance_variant,
        "inputs_allowlist": list(ge.REQUIRED_INPUTS_ALLOWLIST),
        "forbidden_inputs": list(ge.REQUIRED_FORBIDDEN_INPUTS),
        "uniform_blind_declaration": ge.POLICY_UNIFORM_BLIND_DECLARATION,
        "cohort_independence_declaration": ge.POLICY_COHORT_INDEPENDENCE_DECLARATION,
        "llm_identity": {
            "provider": provider_name,
            "model": model,
            "prompt_template_sha256": PROMPT_TEMPLATE_SHA256,
            "decode_parameters": decode_parameters,
        },
        "output_artifact_rule": {
            "artifact_format": CANDIDATE_SCHEMA,
            "digest_algorithm": "sha256",
            "per_row_artifacts": True,
        },
        "candidate_artifact_format": CANDIDATE_SCHEMA,
        "llm_output_boundary": ge.POLICY_LLM_BOUNDARY,
    }


def run_generation(
    benchmark_cases: list,
    benchmark_bytes: bytes,
    provider,
    decode_parameters: dict,
    workspace: Path,
    rows: list | None = None,
    actor: str = "generation-runner",
    timestamp: str = "undeclared",
    overwrite: bool = False,
    guidance_variant: str = "protection",
) -> dict:
    """Run the generation session. Returns a summary; artifacts are written to
    the workspace. Fail-closed: any row whose draft is rejected makes the whole
    run incomplete — partial candidate sets never ship as a manifest."""
    rows = rows or CORPUS_ROWS
    if workspace.exists() and any(workspace.iterdir()):
        if not overwrite:
            return {"status": "incomplete", "rejections": ["workspace is non-empty — stale prompt/draft/candidate contamination risk; pass overwrite explicitly to clean"], "boundary": "workspace hygiene fail-closed"}
        import shutil
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    candidates_dir = workspace / "candidates"
    candidates_dir.mkdir(exist_ok=True)
    # input byte self-containment: the uniform-blind benchmark input bytes are
    # copied byte-exact into the workspace so the evidence bundle carries them —
    # a consumer can recompute the digest over bundle bytes instead of trusting a
    # producer-declared external path. the access log reference is the bundle-relative
    # artifact location, never the original external path.
    benchmark_sha256 = sha256_bytes(benchmark_bytes)
    inputs_dir = workspace / "inputs"
    inputs_dir.mkdir(exist_ok=True)
    benchmark_copy_path = inputs_dir / "benchmark.json"
    benchmark_copy_path.write_bytes(benchmark_bytes)
    readback_digest = sha256_bytes(benchmark_copy_path.read_bytes())
    if readback_digest != benchmark_sha256:
        return {"status": "incomplete", "rejections": ["benchmark input copy digest diverges from input bytes — write corruption, fail closed"], "boundary": "input byte identity fail-closed"}
    access_log: list = [{
        "artifact_reference": BENCHMARK_INPUT_REFERENCE,
        "artifact_sha256": benchmark_sha256,
        "declared_purpose": "original benchmark defect metadata input (outcome fields stripped before use) — byte-exact copy inside the workspace, digest recomputable from bundle bytes",
    }]

    by_key = {}
    for case in benchmark_cases:
        if isinstance(case, dict) and "id" in case and "run" in case:
            by_key[(case["id"], case["run"])] = case

    rejections: list = []
    refusals: dict = {}
    written: dict = {}
    for cid, run in rows:
        case = by_key.get((cid, run))
        if case is None:
            rejections.append(f"{cid}/run{run}: no benchmark case metadata")
            continue
        try:
            sanitized = sanitize_case_metadata(case)
        except ValueError as exc:
            rejections.append(f"{cid}/run{run}: {exc}")
            continue
        prompt = build_prompt(sanitized["metadata"], guidance_variant)
        try:
            raw = provider.complete(prompt, decode_parameters)
        except ProviderError as exc:
            rejections.append(f"{cid}/run{run}: provider failure — {exc}")
            continue
        # digest chain: prompt bytes are always preserved; raw draft bytes are
        # preserved only after passing the secret scan — secret-bearing drafts
        # are never written anywhere.
        prompt_rel = f"generation/prompts/{cid}/run{run}.txt"
        prompt_path = workspace / prompt_rel
        prompt_path.parent.mkdir(parents=True, exist_ok=True)
        prompt_bytes = prompt.encode("utf-8")
        prompt_path.write_bytes(prompt_bytes)
        candidate, reason = adopt_draft(raw, provider.provenance_class, POLICY_ID)
        if candidate is None:
            if reason is not None and reason.startswith(v2.MODEL_REFUSAL_REJECTION_PREFIX):
                # verbatim FAIL is the prompt-contracted escape hatch — a
                # model-refusal accounting category, never a shipping failure.
                # the FAIL response bytes themselves are never persisted as a
                # draft; only their digest and byte_count enter the record.
                fail_bytes = raw.encode("utf-8")
                refusals[f"{cid}/run{run}"] = {
                    "cohort_key": {"id": cid, "run": run},
                    "fail_bytes_sha256": sha256_bytes(fail_bytes),
                    "byte_count": len(fail_bytes),
                    "rejection_record": reason,
                }
            else:
                rejections.append(f"{cid}/run{run}: {reason}")
            continue
        guard_problems = validate_overstrengthening_guards(candidate, sanitized["metadata"].get("requires", "true"))
        if guard_problems:
            rejections.append(f"{cid}/run{run}: over-strengthening guard rejection — {guard_problems[0]}")
            continue
        draft_rel = f"generation/drafts/{cid}/run{run}.json"
        draft_path = workspace / draft_rel
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_bytes = raw.encode("utf-8")
        draft_path.write_bytes(draft_bytes)
        candidate_bytes = canonical_json(candidate)
        rel = CANDIDATE_REFERENCE_SCHEME.format(id=cid, run=run)
        path = workspace / "candidates" / cid / f"run{run}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(candidate_bytes)
        written[f"{cid}/run{run}"] = {
            "reference": rel,
            "sha256": sha256_bytes(candidate_bytes),
            "byte_count": len(candidate_bytes),
            "cohort_key": {"id": cid, "run": run},
            "chain": {
                "prompt_reference": prompt_rel,
                "prompt_sha256": sha256_bytes(prompt_bytes),
                "draft_reference": draft_rel,
                "draft_sha256": sha256_bytes(draft_bytes),
                "candidate_reference": rel,
                "candidate_sha256": sha256_bytes(candidate_bytes),
            },
        }

    if rejections:
        return {"status": "incomplete", "rejections": rejections, "boundary": "partial candidate sets never ship — fail closed"}

    # exact accounting invariant: every row is either adopted (written) or
    # model-refused (refusals) — nothing may fall outside both categories.
    # unknown gaps are impossible by loop construction, but the invariant is
    # machine-checked here anyway because downstream coverage pins depend on it.
    all_keys = {f"{cid}/run{run}" for cid, run in rows}
    adopted_keys = set(written)
    refused_keys = set(refusals)
    if adopted_keys & refused_keys or adopted_keys | refused_keys != all_keys:
        return {"status": "incomplete", "rejections": ["row accounting invariant violated — adopted ∪ refused must equal the corpus row set exactly and disjointly"], "boundary": "exact coverage accounting fail-closed"}

    # candidate manifest v0 — adopted rows only. refusals are first-class
    # accounting in their own artifact, never silent omissions.
    entries = []
    for cid, run in rows:
        item = written.get(f"{cid}/run{run}")
        if item is None:
            continue
        entries.append({
            "cohort_key": item["cohort_key"],
            "artifact_reference": item["reference"],
            "sha256": item["sha256"],
            "byte_count": item["byte_count"],
        })
    manifest = {"schema_version": v2.CANDIDATE_MANIFEST_SCHEMA, "entries": entries}
    manifest_problems = v2.validate_candidate_manifest(manifest, expected_keys=adopted_keys)
    if manifest_problems:
        return {"status": "incomplete", "rejections": [f"manifest invalid: {manifest_problems[0]}"], "boundary": "invalid manifest never ships"}
    manifest_bytes = canonical_json(manifest)
    manifest_path = workspace / MANIFEST_RELATIVE_PATH
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_bytes(manifest_bytes)

    # generation refusals artifact — always emitted, even when empty: exact
    # accounting requires the artifact to exist so downstream pins never have
    # to guess whether zero refusals means "no refusals" or "not recorded".
    refusals_doc = {
        "schema_version": v2.REFUSALS_SCHEMA,
        "entries": [refusals[key] for key in sorted(refusals)],
    }
    refusals_problems = v2.validate_generation_refusals(refusals_doc)
    if refusals_problems:
        return {"status": "incomplete", "rejections": [f"refusals invalid: {refusals_problems[0]}"], "boundary": "invalid refusals never ship"}
    refusals_bytes = canonical_json(refusals_doc)
    refusals_path = workspace / REFUSALS_RELATIVE_PATH
    refusals_path.parent.mkdir(parents=True, exist_ok=True)
    refusals_path.write_bytes(refusals_bytes)

    # policy document
    policy = build_policy_document(provider.provider, provider.model, decode_parameters, guidance_variant)
    policy_problems = ge.validate_generation_policy(policy)
    if policy_problems:
        return {"status": "incomplete", "rejections": [f"self-emitted policy invalid: {policy_problems[0]}"], "boundary": "invalid policy never ships"}
    policy_bytes = canonical_json(policy)
    policy_path = workspace / POLICY_RELATIVE_PATH
    policy_path.write_bytes(policy_bytes)

    # freeze handoff: machine-readable binding the freeze generator validates
    # fail-closed. emitted before the evidence workspace scan so the handoff
    # itself is covered by the workspace manifest; the evidence chain never
    # needs the handoff's own digest.
    handoff = {
        "schema_version": "mumei-demo.iteration2-generation-freeze-handoff/v0",
        "manifest_digest": sha256_bytes(manifest_bytes),
        "manifest_reference": "artifact://candidates/manifest.json",
        "byte_count": len(manifest_bytes),
        "refusals": {"reference": "artifact://candidates/refusals.json", "sha256": sha256_bytes(refusals_bytes), "byte_count": len(refusals_bytes)},
        "policy_document": {"reference": "artifact://policy.json", "sha256": sha256_bytes(policy_bytes)},
        "policy_id": policy["policy_id"],
        "provenance_class": provider.provenance_class,
    }
    handoff_path = workspace / "freeze_handoff.json"
    handoff_path.write_bytes(canonical_json(handoff))

    # generation evidence v0 — workspace manifest covers every file written
    workspace_manifest = []
    for file in sorted(workspace.rglob("*")):
        if file.is_file() and file.name != "evidence.json":
            data = file.read_bytes()
            workspace_manifest.append({
                "path": str(file.relative_to(workspace)),
                "sha256": sha256_bytes(data),
                "byte_count": len(data),
            })
    row_artifact_chain = []
    for cid, run in rows:
        item = written.get(f"{cid}/run{run}")
        if item is None:
            continue
        row_artifact_chain.append({"cohort_key": item["cohort_key"], **item["chain"]})
    evidence = {
        "schema_version": ge.EVIDENCE_SCHEMA,
        "policy_document": {"reference": POLICY_RELATIVE_PATH, "sha256": sha256_bytes(policy_bytes)},
        "workspace_manifest": workspace_manifest,
        "access_log": access_log,
        "row_artifact_chain": row_artifact_chain,
        "completion_declaration": {
            "declared_timestamp": timestamp,
            "candidate_manifest_digest": sha256_bytes(manifest_bytes),
            "actor_identity": actor,
        },
        "trust_boundary": ge.EVIDENCE_TRUST_BOUNDARY,
        "timestamped_commitment": None,
    }
    evidence_problems = ge.validate_generation_evidence(evidence)
    if evidence_problems:
        return {"status": "incomplete", "rejections": [f"self-emitted evidence invalid: {evidence_problems[0]}"], "boundary": "invalid evidence never ships"}
    evidence_path = workspace / "evidence.json"
    evidence_path.write_bytes(canonical_json(evidence))

    return {
        "status": "completed",
        "rows": len(rows),
        "generation_refused": len(refusals),
        "distinct_candidate_digests": len({e["sha256"] for e in entries}),
        "manifest": str(manifest_path),
        "policy": str(policy_path),
        "evidence": str(evidence_path),
        "boundary": "synthetic/mock generation rehearsal — candidates are untested draft contracts, never verified or quality-assessed",
    }


def load_benchmark(path: Path) -> tuple[list, bytes]:
    data = path.read_bytes()
    doc = json.loads(data.decode("utf-8"))
    cases = doc.get("cases") if isinstance(doc, dict) else None
    if not isinstance(cases, list):
        raise ValueError("benchmark artifact has no cases array")
    return cases, data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 candidate generation runner — uniform-blind, mock-provider machinery")
    parser.add_argument("--benchmark", type=Path, required=True, help="pinned benchmark metadata artifact (outcome fields stripped before use)")
    parser.add_argument("--workspace", type=Path, required=True, help="generation workspace output directory")
    parser.add_argument("--mock", action="store_true", help="mock provider — the default explicit rehearsal mode")
    parser.add_argument("--actor", default="generation-runner")
    parser.add_argument("--timestamp", default="undeclared")
    parser.add_argument("--overwrite", action="store_true", help="clean a non-empty workspace — required because stale artifacts are contamination")
    parser.add_argument("--openrouter-model", help="explicit opt-in real OpenRouter adapter with this model id — requires LLM_API_KEY/OPENROUTER_API_KEY in env; never used in tests/CI")
    parser.add_argument("--openrouter-base-url", default="https://openrouter.ai/api/v1/chat/completions", help="OpenRouter-compatible endpoint base URL")
    parser.add_argument("--guidance-variant", choices=["protection", "naturalistic"], default="protection", help="round-7 lane identity — protection carries the R3 copy prohibition verbatim, naturalistic omits it (pre-registration #713)")
    parser.add_argument("--corpus-rows", choices=["round6", "round7"], default="round6", help="row universe — round7 adds extension runs 6/7 for confirmatory/auxiliary defects")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        cases, benchmark_bytes = load_benchmark(args.benchmark)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "incomplete", "rejections": [f"benchmark unreadable: {exc}"]}, indent=2))
        return 2
    if bool(args.mock) == bool(args.openrouter_model):
        print(json.dumps({"status": "incomplete", "rejections": ["exactly one of --mock / --openrouter-model is required — provider selection is always explicit"]}, indent=2))
        return 2
    if args.openrouter_model:
        # explicit opt-in real adapter path. the key comes from the environment
        # exclusively and is never printed — construction failure is fail-closed.
        try:
            provider = OpenRouterProvider(model=args.openrouter_model, base_url=args.openrouter_base_url)
        except ProviderError as exc:
            print(json.dumps({"status": "incomplete", "rejections": [str(exc)]}, indent=2))
            return 2
    else:
        provider = TemplateMockProvider()
    rows = ROUND7_CORPUS_ROWS if args.corpus_rows == "round7" else None
    result = run_generation(
        cases, benchmark_bytes, provider, {"seed": 0, "temperature": 0},
        args.workspace, actor=args.actor, timestamp=args.timestamp, overwrite=args.overwrite,
        rows=rows, guidance_variant=args.guidance_variant,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
