"""Structural validation for the parse_wheel_filename assessment fixture."""

import json
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "scenarios" / "migration_candidate_parse_wheel_filename"

STATUSES = {"formalized", "unformalized", "rejected", "assumed", "needs_review"}


def test_requirements_fixture_structure():
    doc = json.loads((FIXTURE / "requirements.json").read_text())
    assert doc["schema"] == "mumei-demo.requirement-traceability-slice/v0"
    ids = [entry["id"] for entry in doc["requirements"]]
    assert len(ids) == len(set(ids)), "requirement ids must be unique"
    for entry in doc["requirements"]:
        assert entry["status"] in STATUSES
        assert entry["requirement"] and entry["rationale"]
    assert doc["source"]["commit"] == "19a13d0652ab358ac6be3f069a7fb2f1b304ac73"
    assert len(doc["source"]["sha256"]) == 64


def test_provenance_artifact_is_vacuous_and_not_adoption_evidence():
    text = (FIXTURE / "generated_provenance.mm").read_text()
    # The artifact is provenance precisely because it is weak true/true;
    # if it ever carried real contract content this label would be wrong.
    assert "requires: true" in text
    assert "ensures: true" in text
    # The type-unfaithful scalar return is part of the provenance story:
    # the host function returns a four-component tuple.
    assert "-> i64" in text


def test_no_requirement_is_marked_formalized_yet():
    # The assessment verdict is no-go: nothing may silently advance to
    # formalized without a reviewed contract existing.
    doc = json.loads((FIXTURE / "requirements.json").read_text())
    formalized = [e["id"] for e in doc["requirements"] if e["status"] == "formalized"]
    assert formalized == [], f"assessment-stage fixture must not claim formalization: {formalized}"
