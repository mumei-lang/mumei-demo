"""Validate and document the local workflow binding against pinned upstream IDs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_DIR = ROOT / "schemas" / "option-taxonomy"
BINDING_PATH = CONTRACT_DIR / "workflow-lane-binding.v1.json"
UPSTREAM_PATH = CONTRACT_DIR / "mumei-subset.v1.json"
BINDING_SCHEMA = "mumei-demo.workflow-lane-binding/v1"
UPSTREAM_SHA256 = "7430de509da6b2c409147ee99f9c573a330eaebe6b2caa5b7b9628536bb15c1a"


def load_upstream() -> dict:
    data = UPSTREAM_PATH.read_bytes()
    if hashlib.sha256(data).hexdigest() != UPSTREAM_SHA256:
        raise ValueError("pinned mumei option contract subset has changed")
    return json.loads(data)


def resolve_lane(capability_id: str, lane_id: str, upstream: dict) -> None:
    if not isinstance(capability_id, str) or capability_id not in upstream["capabilities"]:
        raise ValueError("unknown canonical capability ID")
    if not isinstance(lane_id, str) or lane_id not in upstream["lane_bindings"]:
        raise ValueError("unknown canonical lane ID")
    if upstream["lane_bindings"][lane_id] != capability_id:
        raise ValueError("canonical lane does not belong to capability")


def validate_binding(binding: dict, upstream: dict) -> None:
    if not isinstance(binding, dict) or set(binding) != {
        "schema_version", "mapping_revision", "producer_repo", "taxonomy_ref",
        "capability_contract_ref", "surface_kind", "source", "capability_id",
        "execution_lane_instance_id", "effect_facets", "evidence_identity_roles",
    }:
        raise ValueError("malformed workflow binding")
    for key, value in {
        "schema_version": BINDING_SCHEMA,
        "producer_repo": "mumei-lang/mumei-demo",
        "surface_kind": "workflow_lane",
        "taxonomy_ref": upstream["taxonomy_ref"],
        "capability_contract_ref": upstream["capability_contract_ref"],
    }.items():
        if binding[key] != value:
            raise ValueError(f"unsupported workflow binding {key}")
    source = binding["source"]
    if (
        not isinstance(binding["mapping_revision"], str) or not binding["mapping_revision"]
        or not isinstance(source, dict) or set(source) != {"workflow", "job_id", "step_id"}
        or not all(isinstance(value, str) and value.strip() for value in source.values())
    ):
        raise ValueError("malformed workflow binding source or revision")
    facets = binding["effect_facets"]
    if (
        not isinstance(facets, list) or not facets
        or any(not isinstance(facet, str) or facet not in upstream["effect_facets"] for facet in facets)
        or len(facets) != len(set(facets))
    ):
        raise ValueError("unknown or malformed canonical effect facets")
    if binding["evidence_identity_roles"] != sorted({upstream["effect_facets"][facet] for facet in facets}):
        raise ValueError("evidence identity roles do not match taxonomy facets")
    resolve_lane(binding["capability_id"], binding["execution_lane_instance_id"], upstream)


def resolve_workflow_step(binding: dict, workflow: dict) -> dict:
    source = binding["source"]
    job = workflow.get("jobs", {}).get(source["job_id"], {})
    steps = [step for step in job.get("steps", []) if step.get("id") == source["step_id"]]
    if len(steps) != 1 or not steps[0].get("run"):
        raise ValueError("bound workflow step is missing, ambiguous, or not a run step")
    return steps[0]


def render_binding(binding: dict, upstream: dict) -> str:
    validate_binding(binding, upstream)
    source = binding["source"]
    return (
        "# Workflow lane binding\n\n"
        "<!-- Generated from schemas/option-taxonomy/workflow-lane-binding.v1.json. -->\n\n"
        f"- Workflow: `{source['workflow']}`\n"
        f"- Job / step: `{source['job_id']}` / `{source['step_id']}`\n"
        f"- Canonical capability: `{binding['capability_id']}`\n"
        f"- Canonical execution lane: `{binding['execution_lane_instance_id']}`\n"
        f"- Effect facets: {', '.join(f'`{facet}`' for facet in binding['effect_facets'])}\n"
        f"- Evidence identity roles: {', '.join(f'`{role}`' for role in binding['evidence_identity_roles'])}\n"
        f"- Upstream revision: [mumei@`{upstream['commit'][:12]}`]"
        f"(https://github.com/mumei-lang/mumei/tree/{upstream['commit']}/conformance)\n\n"
        "This static binding identifies the workflow step, not the shell command it runs. "
        "It does not assert that any particular run executed or satisfied consumer policy.\n\n"
        "See the [consumer fixture](../tests/fixtures/option-taxonomy/README.md) for the "
        "runtime, policy, and matrix-version boundaries.\n"
    )
