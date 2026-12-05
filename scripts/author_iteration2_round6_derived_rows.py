"""Round-6 measurement_rows_derived extension authoring — verbatim-copy assembly.

Pre-registered in #697 follow-up commitment: run4/run5 derived labels copied
verbatim from the base run row (base = run 1 per defect; TS01-D07 base = run 3).
Justification: the authored benchmark case is the same logical case by
fail-closed-verified construction and shares the same specimen bytes — the
labels are specimen properties, so verbatim copy is the honest assembly,
never a re-measurement, never a harmonization.

Outcome-awareness boundary: this machinery copies EXISTING iteration-1 labels
mechanically — it never measures, never executes, never derives. The copy
provenance is recorded per row. TS01-D07 run-2 divergence is iteration-1
measurement history, preserved untouched.
"""

import json

CORPUS_DEFECTS = [
    "GO03-D06", "PY01-D10", "PY03-D03", "RS01-D04", "RS03-D02",
    "SOL01-D07", "SOL03-D08", "TS01-D07", "TS03-D04", "TS03-D09",
    "PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01",
]
BASE_RUN = {d: 1 for d in CORPUS_DEFECTS}
BASE_RUN["TS01-D07"] = 3

LABEL_FIELDS = (
    "corrected_validation_status", "is_correct_behavior", "is_false_acceptance",
    "iteration_justified", "proof_attempt_reached", "routed_to_review", "terminal_state",
)


def author_derived_rows(derived_rows):
    """Produce run4/run5 derived rows by verbatim copy from base runs. Fail-closed:
    missing base row or missing label field aborts. Returns (authored, count)."""
    by_key = {(r["id"], r["run"]): r for r in derived_rows}
    authored = []
    for defect in CORPUS_DEFECTS:
        base_run = BASE_RUN[defect]
        base = by_key.get((defect, base_run))
        if base is None:
            raise ValueError(f"{defect}: base run{base_run} derived row missing — refused fail-closed")
        for field in LABEL_FIELDS:
            if field not in base:
                raise ValueError(f"{defect}: base row missing label field {field} — refused fail-closed")
        for run in (4, 5):
            row = dict(base)
            row["id"] = defect
            row["run"] = run
            row["derived_copy_provenance"] = "authored-round6-verbatim-copy"
            authored.append(row)
    return authored, len(authored)


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="round-6 derived-rows extension authoring — verbatim-copy assembly, fail-closed")
    parser.add_argument("derived", help="vendored measurement_rows_derived.json")
    parser.add_argument("--output", required=True, help="extended derived rows json output path")
    return parser


def main():  # pragma: no cover - exercised via tests
    args = build_parser().parse_args()
    with open(args.derived) as f:
        doc = json.load(f)
    authored, count = author_derived_rows(doc["rows"])
    extended = dict(doc)
    extended["rows"] = doc["rows"] + authored
    with open(args.output, "w") as f:
        json.dump(extended, f, indent=1)
        f.write("\n")
    print(f"authored {count} derived rows — total {len(extended['rows'])}")


if __name__ == "__main__":  # pragma: no cover
    main()
