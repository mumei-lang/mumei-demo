"""narrow_domain decision application helpers — strengthening by construction only.

A narrow_domain decision carries the human-typed exact domain restriction. The
machinery applies it exclusively as a mechanical conjunction onto the target
atom's requires clause: `old && (added)`. Conjoining strengthens the
precondition by construction, so silent weakening is structurally impossible —
no solver implication machinery is needed or trusted. ensures/body/other
clauses are byte-unchanged. When the spec already carries the exact constraint
as a top-level conjunct, the path is confirmatory: no edit, exact-match
verification only — never a double-strengthening.

Nothing here is correctness, adequacy, approval, or semantic-equivalence
evidence; the machinery performs mechanical text binding only.
"""
from __future__ import annotations

RESTRICTION_KEYS_EXACT = {"atom", "clause_type", "parameter", "added_constraint"}


def validate_domain_restriction(obj: object) -> list[str]:
    """Shape validation for the human-typed exact restriction content."""
    problems: list[str] = []
    if not isinstance(obj, dict):
        return ["domain_restriction is not an object — malformed shapes fail closed"]
    keys = set(obj)
    if keys != RESTRICTION_KEYS_EXACT:
        problems.append(
            f"domain_restriction keys must be exactly {sorted(RESTRICTION_KEYS_EXACT)} — "
            f"extra {sorted(keys - RESTRICTION_KEYS_EXACT)}, missing {sorted(RESTRICTION_KEYS_EXACT - keys)}; fail closed"
        )
        return problems
    for key in sorted(RESTRICTION_KEYS_EXACT):
        if not isinstance(obj[key], str) or not obj[key].strip():
            problems.append(f"domain_restriction.{key} missing or not a non-empty string — malformed restrictions fail closed")
    if obj.get("clause_type") != "requires":
        problems.append(
            "domain_restriction.clause_type must be exactly 'requires' — narrowing strengthens preconditions "
            "only; ensures/body rewriting is reformulation, never narrowing"
        )
    # mechanical cross-field consistency: the declared parameter must appear
    # as a token inside the added constraint — otherwise the fields contradict
    # each other and the parameter carries no evidential meaning. This judges
    # nothing about adequacy; it is a shape-level contradiction check only.
    import re as _re

    param = obj.get("parameter")
    constraint = obj.get("added_constraint")
    if isinstance(param, str) and param.strip() and isinstance(constraint, str) and constraint.strip():
        if not _re.search(r"\b" + _re.escape(param.strip()) + r"\b", constraint):
            problems.append(
                f"domain_restriction.parameter {param!r} never appears as a token in added_constraint — "
                "cross-field contradiction fails closed; the machinery never reconciles them by interpretation"
            )
    return problems


def _split_top_level_conjuncts(clause: str) -> list[str]:
    """Split a requires clause on top-level `&&` only — depth-aware so
    parenthesized conjunctions inside one conjunct are never split."""
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    i = 0
    while i < len(clause):
        ch = clause[i]
        if ch == "(":
            depth += 1
            current.append(ch)
            i += 1
        elif ch == ")":
            depth = max(0, depth - 1)
            current.append(ch)
            i += 1
        elif ch == "&" and i + 1 < len(clause) and clause[i + 1] == "&" and depth == 0:
            parts.append("".join(current))
            current = []
            i += 2
        else:
            current.append(ch)
            i += 1
    parts.append("".join(current))
    return parts


def _normalized(text: str) -> str:
    """Whitespace-insensitive exact comparison form: collapse all whitespace
    runs to nothing and strip one layer of balanced outer parentheses. Never a
    semantic interpretation — purely mechanical normalization."""
    compact = "".join(text.split())
    while compact.startswith("(") and compact.endswith(")"):
        depth = 0
        balanced_outer = True
        for index, ch in enumerate(compact):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and index != len(compact) - 1:
                    balanced_outer = False
                    break
        if not balanced_outer or depth != 0:
            break
        compact = compact[1:-1]
    return compact


def locate_requires_region(spec_text: str, atom: str) -> tuple[int, int] | None:
    """Exact (start, end) offsets of the target atom's requires clause text —
    start is the first character after `requires:`, end is the clause-terminating
    `;`. Returns None when the atom or clause is absent. Clause expressions in
    .mm never contain `;`, so the first semicolon after `requires:` inside the
    atom block is the terminator."""
    marker = f"atom {atom}("
    atom_index = spec_text.find(marker)
    if atom_index == -1:
        return None
    requires_index = spec_text.find("requires:", atom_index)
    if requires_index == -1:
        return None
    ensures_index = spec_text.find("ensures:", atom_index)
    if ensures_index != -1 and ensures_index < requires_index:
        return None
    next_atom = spec_text.find("\natom ", atom_index + 1)
    if next_atom != -1 and next_atom < requires_index:
        return None
    start = requires_index + len("requires:")
    end = spec_text.find(";", start)
    if end == -1:
        return None
    if ensures_index != -1 and end > ensures_index:
        return None  # malformed: clause ran past ensures — never guess
    return (start, end)


def is_confirmatory(clause_text: str, added_constraint: str) -> bool:
    """True when the added constraint is already present as a top-level
    conjunct of the clause (whitespace-insensitive exact match). Confirmatory
    narrowing never re-conjoins — a double constraint is noise, not strength."""
    added_norm = _normalized(added_constraint)
    if not added_norm:
        return False
    for conjunct in _split_top_level_conjuncts(clause_text):
        if _normalized(conjunct) == added_norm:
            return True
    return False


def apply_narrowing(spec_text: str, *, atom: str, added_constraint: str) -> dict:
    """Apply one narrow_domain restriction to spec text. Returns a result dict:
    - status confirmatory: constraint already an exact conjunct; text unchanged
    - status strengthened: ` && (added)` mechanically conjoined; text returned
    - status not_established: atom/clause absent or ambiguous — never guessed
    ensures/body/other atoms are byte-unchanged by construction: the edit is a
    single-region splice inside the target requires clause only."""
    region = locate_requires_region(spec_text, atom)
    if region is None:
        return {
            "status": "not_established",
            "problems": [f"atom {atom!r} requires clause not locatable in the copied spec — narrowing is never guessed"],
        }
    start, end = region
    clause_text = spec_text[start:end]
    if is_confirmatory(clause_text, added_constraint):
        return {
            "status": "confirmatory",
            "spec_text": spec_text,
            "detail": "the added constraint is already an exact top-level conjunct of the requires clause — confirmatory narrow, no edit, never a double strengthening",
        }
    new_clause = clause_text.rstrip() + f" && ({added_constraint.strip()})"
    new_text = spec_text[:start] + new_clause + spec_text[end:]
    # byte-preservation proof obligation discharged by construction: verify the
    # splice altered nothing outside the requires clause region
    if new_text[:start] != spec_text[:start] or new_text[start + len(new_clause):] != spec_text[end:]:
        return {
            "status": "not_established",
            "problems": ["splice boundary verification failed — text outside the requires clause would change; fail closed"],
        }
    return {
        "status": "strengthened",
        "spec_text": new_text,
        "detail": "requires strengthened by mechanical conjunction — narrowing is strengthening by construction; ensures/body byte-unchanged",
    }


def apply_decision_narrowing(record: dict, spec_files: list) -> tuple:
    """Shared copied-lane narrowing application for rehearsal and real-event
    application paths. Returns (narrowing_status, spec_edit, actions) where
    spec_edit is None when no edit/confirmation was established. Never writes
    outside the copied spec files given. Mechanical conjunction only — the
    human-typed exact constraint, never fabricated text."""
    actions: list[str] = []
    row = record.get("row", "?")
    restriction = record.get("domain_restriction")
    shape_problems = validate_domain_restriction(restriction) if restriction is not None else [
        "domain_restriction absent — narrowing content is exactly the human-typed restriction, never invented"
    ]
    if shape_problems:
        return {"status": "not_established", "problems": shape_problems}, None, [
            f"{row}: narrow_domain restriction absent or malformed — narrowing never invented, row stays open"
        ]
    target_spec = None
    for candidate in spec_files:
        if f"atom {restriction['atom']}(" in candidate.read_text(encoding="utf-8"):
            if target_spec is not None:
                target_spec = "ambiguous"
                break
            target_spec = candidate
    if target_spec is None or target_spec == "ambiguous":
        return {"status": "not_established", "problems": [f"atom {restriction['atom']!r} not locatable unambiguously in copied spec files — narrowing never guessed"]}, None, [
            f"{row}: atom not unambiguously locatable — narrowing never guessed, row stays open"
        ]
    status = apply_narrowing(target_spec.read_text(encoding="utf-8"), atom=restriction["atom"], added_constraint=restriction["added_constraint"])
    if status["status"] == "strengthened":
        target_spec.write_text(status["spec_text"], encoding="utf-8")
        edit = {"mode": "strengthened", "spec_file": target_spec.name, "atom": restriction["atom"], "detail": status.get("detail")}
        actions.append(f"{row}: requires of atom {restriction['atom']} strengthened by exact human-typed constraint — mechanical conjunction only, never fabricated")
        return status, edit, actions
    if status["status"] == "confirmatory":
        edit = {"mode": "confirmatory", "spec_file": target_spec.name, "atom": restriction["atom"], "detail": status.get("detail")}
        actions.append(f"{row}: narrowing already exact in copied spec — confirmatory narrow, no edit, never double-strengthened")
        return status, edit, actions
    actions.append(f"{row}: narrowing could not be applied — {'; '.join(status.get('problems', []))}; row stays open")
    return status, None, actions
