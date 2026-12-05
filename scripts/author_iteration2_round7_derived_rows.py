"""Round-7 measurement_rows_derived extension authoring — verbatim-copy assembly.

Pre-registered in #713: run6/run7 derived labels for the six confirmatory/
auxiliary extension defects copied verbatim from the base run row (base = run 1).
Same discipline as round-6: same logical case by fail-closed-verified
construction, labels are specimen properties, verbatim copy is honest assembly,
never a re-measurement. Copy provenance recorded per row.
"""

import json

EXTENSION_DEFECTS = [
    "GO03-D06", "RS01-D04", "SOL03-D08", "PY03-D03", "SOL01-D07", "TS03-D04",
]
BASE_RUN = {d: 1 for d in EXTENSION_DEFECTS}

LABEL_FIELDS = (
    "corrected_validation_status", "is_correct_behavior", "is_false_acceptance",
    "iteration_justified", "proof_attempt_reached", "routed_to_review", "terminal_state",
)


def author_derived_rows(derived_rows):
    """Produce run6/run7 derived rows by verbatim copy from base runs. Fail-closed."""
    by_key = {(r["id"], r["run"]): r for r in derived_rows}
    authored = []
    for defect in EXTENSION_DEFECTS:
        base_run = BASE_RUN[defect]
        base = by_key.get((defect, base_run))
        if base is None:
            raise ValueError(f"{defect}: base run{base_run} derived row missing — refused fail-closed")
        for field in LABEL_FIELDS:
            if field not in base:
                raise ValueError(f"{defect}: base row missing label field {field} — refused fail-closed")
        for run in (6, 7):
            row = dict(base)
            row["id"] = defect
            row["run"] = run
            row["derived_copy_provenance"] = "authored-round7-verbatim-copy"
            authored.append(row)
    return authored, len(authored)


def build_parser():
    import argparse

    parser = argparse.ArgumentParser(description="round-7 derived-rows extension authoring — verbatim-copy assembly, fail-closed")
    parser.add_argument("derived", help="vendored measurement_rows_derived json (round-6 extended)")
    parser.add_argument("--output", required=True, help="extended derived rows json output path")
    return parser


def main():  # pragma: no cover
    args = build_parser().parse_args()
    with open(args.derived) as f:
        doc = json.load(f)
    rows = doc["rows"]
    authored, count = author_derived_rows(rows)
    out = dict(doc)
    out["rows"] = rows + authored
    with open(args.output, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(f"authored {count} derived rows — total {len(out['rows'])}")


if __name__ == "__main__":  # pragma: no cover
    main()
