#!/usr/bin/env python3
"""iteration-2 bundle tarball structural validation — packaging defect prevention.

Round-3 lesson: packaging-invocation defects recurred (generation evidence
omission, nested tarball structure). The bundle bytes were correct in each
case, but the consumer must never receive a structurally broken tarball.
This validator fail-closed checks a packaged tarball:

- single root directory, no nested bundle copies anywhere in the tree
- generation_evidence.json present at the root
- every PINNED_SOURCE.json-declared file present at its declared path with
  matching sha256
- root file inventory exactly matches the PINNED_SOURCE declaration (no
  undeclared files, no missing files)

This validates packaging structure only — never correctness, adequacy, or any
semantic property of the evidence inside.
"""
import hashlib
import json
import sys
import tarfile
from pathlib import Path


def validate_tarball(tarball: Path) -> tuple[dict, list[str]]:
    problems: list[str] = []
    if not tarball.is_file():
        return {}, [f"tarball missing: {tarball}"]
    with tarfile.open(tarball, "r:gz") as tf:
        names = tf.getnames()
        members = {n: tf.extractfile(n).read() for n in names if tf.getmember(n).isfile()}

    # single root: every entry shares exactly one leading directory
    roots = {n.split("/")[0] for n in names if n != "."}
    if len(roots) != 1:
        problems.append(f"tarball must have exactly one root directory, found: {sorted(roots)}")
        return {}, problems
    root = next(iter(roots))
    prefix = root + "/"

    # no nesting: no second bundle-shaped directory anywhere below the root
    nested = [n for n in names if n.startswith(prefix) and len(n.split("/")) > 2 and n.split("/")[1].startswith("it2-") and "bundle" in n.split("/")[1]]
    nested += [n for n in names if n.count("PINNED_SOURCE.json") and n != prefix + "PINNED_SOURCE.json"]
    if nested:
        problems.append(f"nested bundle structure detected: {sorted(set(n.split('/')[1] for n in nested))[:4]}")

    files = {n[len(prefix):]: b for n, b in members.items() if n.startswith(prefix)}
    if "generation_evidence.json" not in files:
        problems.append("generation_evidence.json missing at bundle root — generation lane cannot verify")
    if "PINNED_SOURCE.json" not in files:
        problems.append("PINNED_SOURCE.json missing at bundle root")
        return {"root": root}, problems

    pinned = json.loads(files["PINNED_SOURCE.json"])
    declared = {f["path"]: f["sha256"] for f in pinned.get("files", [])}
    for path, sha in sorted(declared.items()):
        if path not in files:
            problems.append(f"declared file missing: {path}")
        elif hashlib.sha256(files[path]).hexdigest() != sha:
            problems.append(f"declared file digest mismatch: {path}")
    # PINNED_SOURCE.json cannot pin its own bytes — it is the one legitimate
    # undeclared file at the root.
    undeclared = sorted(set(files) - set(declared) - {"PINNED_SOURCE.json"})
    if undeclared:
        problems.append(f"undeclared files present ({len(undeclared)}): {undeclared[:5]}")
    return {"root": root, "file_count": len(files), "declared": len(declared)}, problems


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_iteration2_bundle_tarball.py <tarball>", file=sys.stderr)
        return 2
    info, problems = validate_tarball(Path(sys.argv[1]))
    print(json.dumps({"status": "fail" if problems else "pass", "problems": problems, **info}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
