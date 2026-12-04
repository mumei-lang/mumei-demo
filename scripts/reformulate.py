"""reformulate decision application helpers — exact human-typed clause replacement.

A reformulate decision carries human-typed exact revised clauses. Unlike
narrowing, replacement has NO strengthening guarantee: the new clause may be
weaker, stronger, or unrelated. The machinery therefore never hides anything:
every replacement is disclosed as an exact before/after diff in the
application artifact, and the decision remains a business/domain record —
never correctness, adequacy, approval, or semantic-equivalence evidence.

The machinery performs mechanical text replacement only. No interpretation,
no completion, no LLM generation, no fabrication. Body rewriting is not
permitted: `body` is implementation content, not a spec clause surface, and
rewriting it would conflate specification reformulation with code generation
— fail closed by schema.
"""
from __future__ import annotations

REVISED_CLAUSE_KEYS_EXACT = {"atom", "clause_type", "clause_text"}

# .mm clause surface: requires/ensures are the specification clauses. body is
# implementation content, never a clause — body rewriting is not reformulation
# and is schema-rejected.
CLAUSE_TYPES_ALLOWED = {"requires", "ensures"}


def validate_revised_clauses(obj: object) -> list[str]:
    """Shape validation for the human-typed exact revised clause list."""
    problems: list[str] = []
    if not isinstance(obj, list):
        return ["revised_clauses is not a list — malformed shapes fail closed"]
    if not obj:
        return ["revised_clauses is empty — a reformulate decision without exact revised content is meaningless, fail closed"]
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(obj):
        if not isinstance(item, dict):
            problems.append(f"revised_clauses[{index}] is not an object — malformed shapes fail closed")
            continue
        keys = set(item)
        if keys != REVISED_CLAUSE_KEYS_EXACT:
            problems.append(
                f"revised_clauses[{index}] keys must be exactly {sorted(REVISED_CLAUSE_KEYS_EXACT)} — "
                f"extra {sorted(keys - REVISED_CLAUSE_KEYS_EXACT)}, missing {sorted(REVISED_CLAUSE_KEYS_EXACT - keys)}; fail closed"
            )
            continue
        for key in sorted(REVISED_CLAUSE_KEYS_EXACT):
            if not isinstance(item[key], str) or not item[key].strip():
                problems.append(f"revised_clauses[{index}].{key} missing or not a non-empty string — malformed content fails closed")
        clause_type = item.get("clause_type")
        if isinstance(clause_type, str) and clause_type not in CLAUSE_TYPES_ALLOWED:
            problems.append(
                f"revised_clauses[{index}].clause_type {clause_type!r} outside {sorted(CLAUSE_TYPES_ALLOWED)} — "
                "body is implementation content, not a spec clause; unknown clause surfaces fail closed"
            )
        text = item.get("clause_text")
        if isinstance(text, str):
            if text != text.strip():
                problems.append(
                    f"revised_clauses[{index}].clause_text has leading/trailing whitespace — the replacement must be "
                    "exactly the human-typed bytes; normalization is never invented, fail closed"
                )
            if ";" in text:
                problems.append(
                    f"revised_clauses[{index}].clause_text contains ';' — the clause terminator can never be part of "
                    "clause content; structural corruption fails closed"
                )
            if "body:" in text or "\natom " in text:
                problems.append(
                    f"revised_clauses[{index}].clause_text contains structure keywords — clause content never carries "
                    "atom or body structure, fail closed"
                )
        pair = (item.get("atom", ""), item.get("clause_type", ""))
        if pair in seen:
            problems.append(f"revised_clauses[{index}] duplicates (atom, clause_type) {pair} — ambiguous replacement target, fail closed")
        seen.add(pair)
    return problems


def locate_clause_region(spec_text: str, atom: str, clause_type: str) -> tuple[int, int] | None:
    """Exact (start, end) offsets of the target atom's clause content — start is
    the first character after `clause_type:`, end is the clause-terminating `;`.
    Returns None when the atom or clause is absent or the clause appears to run
    past the atom structure — malformed shapes are never guessed."""
    marker = f"atom {atom}("
    atom_index = spec_text.find(marker)
    if atom_index == -1:
        return None
    next_atom = spec_text.find("\natom ", atom_index + 1)
    atom_end = next_atom if next_atom != -1 else len(spec_text)
    label = f"{clause_type}:"
    label_index = spec_text.find(label, atom_index, atom_end)
    if label_index == -1:
        return None
    start = label_index + len(label)
    end = spec_text.find(";", start, atom_end)
    if end == -1:
        return None
    segment = spec_text[start:end]
    if "body:" in segment or "\natom " in segment:
        return None  # clause ran past the atom structure — never guess
    # the label must belong to THIS atom's clause surface: a requires label
    # appearing after ensures or vice versa is still in-atom, both fine — but
    # body content must never be matched. body: begins after the clauses; if
    # the label index is past `body:` inside this atom it is not a clause.
    body_index = spec_text.find("body:", atom_index, atom_end)
    if body_index != -1 and label_index > body_index:
        return None
    return (start, end)


def apply_reformulation(spec_text: str, replacements: list[dict]) -> dict:
    """Apply human-typed exact clause replacements to spec text. Returns:
    - status reformulated: all replacements applied; exact per-clause diffs disclosed
    - status not_established: any target absent/ambiguous/malformed — NO partial
      application, the spec text is never half-rewritten
    Text outside every replaced region is byte-unchanged by construction: each
    edit is a single-region splice, boundary-verified per step.
    """
    disclosures: list[dict] = []
    new_text = spec_text
    for item in replacements:
        region = locate_clause_region(new_text, item["atom"], item["clause_type"])
        if region is None:
            return {
                "status": "not_established",
                "problems": [
                    f"atom {item['atom']!r} {item['clause_type']} clause not locatable in the copied spec — "
                    "replacement is never guessed, no partial application"
                ],
            }
        start, end = region
        before_text = new_text[start:end]
        replacement_content = " " + item["clause_text"]
        spliced = new_text[:start] + replacement_content + new_text[end:]
        # splice boundary proof obligation discharged by construction
        if spliced[:start] != new_text[:start] or spliced[start + len(replacement_content):] != new_text[end:]:
            return {
                "status": "not_established",
                "problems": ["splice boundary verification failed — text outside the clause region would change; fail closed"],
            }
        disclosures.append({
            "atom": item["atom"],
            "clause_type": item["clause_type"],
            "before_exact": before_text,
            "after_exact": replacement_content,
        })
        new_text = spliced
    return {
        "status": "reformulated",
        "spec_text": new_text,
        "clause_diffs": disclosures,
        "detail": (
            "clauses replaced with exact human-typed content — replacement carries NO strengthening guarantee; "
            "the exact before/after diff is disclosed, never hidden. Not correctness or adequacy evidence"
        ),
    }


def apply_decision_reformulation(record: dict, spec_files: list) -> tuple:
    """Shared copied-lane reformulation application for rehearsal and real-event
    application paths. Returns (reformulation_status, spec_edit, actions) where
    spec_edit is None when no edit was established. All replacements must apply
    or nothing is written — never a partial reformulation. Mechanical exact
    replacement only — the human-typed content, never fabricated text."""
    actions: list[str] = []
    row = record.get("row", "?")
    revised = record.get("revised_clauses")
    shape_problems = validate_revised_clauses(revised) if revised is not None else [
        "revised_clauses absent — reformulation content is exactly the human-typed clauses, never invented"
    ]
    if shape_problems:
        return {"status": "not_established", "problems": shape_problems}, None, [
            f"{row}: reformulate revised_clauses absent or malformed — content never invented, row stays open"
        ]
    # every target atom must be unambiguously locatable, all inside one spec
    # file set — group by file, fail closed on any ambiguity before writing
    by_file: dict = {}
    for item in revised:
        atom = item["atom"]
        target = None
        for candidate in spec_files:
            if f"atom {atom}(" in candidate.read_text(encoding="utf-8"):
                if target is not None:
                    target = "ambiguous"
                    break
                target = candidate
        if target is None or target == "ambiguous":
            return {"status": "not_established", "problems": [f"atom {atom!r} not locatable unambiguously in copied spec files — replacement never guessed"]}, None, [
                f"{row}: atom {atom!r} not unambiguously locatable — reformulation never guessed, row stays open"
            ]
        by_file.setdefault(target, []).append(item)
    # compute every file's replacement BEFORE writing anything — a failure in
    # any file must leave all files unwritten; partial reformulation across
    # files would hide exactly the incoherence the diff disclosure exists for
    pending: list[tuple] = []
    for target_file, items in by_file.items():
        result = apply_reformulation(target_file.read_text(encoding="utf-8"), items)
        if result["status"] != "reformulated":
            return result, None, [
                f"{row}: reformulation could not be applied — {'; '.join(result.get('problems', []))}; row stays open, no partial write"
            ]
        pending.append((target_file, result))
    per_file_diffs: list[dict] = []
    for target_file, result in pending:
        target_file.write_text(result["spec_text"], encoding="utf-8")
        for diff in result["clause_diffs"]:
            diff["spec_file"] = target_file.name
        per_file_diffs.extend(result["clause_diffs"])
    edit = {
        "mode": "reformulated",
        "spec_files": sorted({d["spec_file"] for d in per_file_diffs}),
        "clause_diffs": per_file_diffs,
        "detail": "exact human-typed clause replacement — full before/after disclosure; no strengthening guarantee, never hidden",
    }
    actions.append(
        f"{row}: {len(per_file_diffs)} clause(s) replaced with exact human-typed content — mechanical replacement only; "
        "diff disclosed in full, never correctness or adequacy evidence"
    )
    return {"status": "reformulated", "clause_diffs": per_file_diffs}, edit, actions
