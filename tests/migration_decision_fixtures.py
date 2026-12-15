"""Copied-lane fixtures for exercising packets that have since been consumed."""

import hashlib
import json
import shutil
from pathlib import Path

import integrate_decision_packet_edges as packet_edges

ROOT = Path(__file__).resolve().parents[1]
PROOFS = ROOT / "proofs" / "human-decision-application"


def consumed_packet(lane: str, row: str) -> Path:
    slug = lane.removeprefix("real_migration_").replace("_", "-")
    return PROOFS / f"{slug}-{row.lower()}-decided" / "decision-packet.consumed.json"


def copy_open_lane(root: Path, lane: str, rows: tuple[str, ...]) -> Path:
    lane_dir = root / "scenarios" / lane
    shutil.copytree(ROOT / "scenarios" / lane, lane_dir)
    return restore_open_rows(lane_dir, rows)


def restore_open_rows(lane_dir: Path, rows: tuple[str, ...]) -> Path:
    packet_dir = lane_dir / "decision_packets"
    packet_dir.mkdir(exist_ok=True)
    req_path = lane_dir / "requirements.json"
    reqs = json.loads(req_path.read_bytes())
    for row in rows:
        source = consumed_packet(lane_dir.name, row)
        shutil.copyfile(source, packet_dir / f"{row}.json")
        shutil.copyfile(source.with_suffix(".md"), packet_dir / f"{row}.md")
        target = next(r for r in reqs["requirements"] if r["id"] == row)
        target["status"] = json.loads(source.read_bytes())["current_status"]
        target.pop("decision", None)
        application = json.loads((source.parent / "application.json").read_bytes())
        for change in application["row_field_changes"]:
            if change["before"] is not None:
                target[change["field"]] = change["before"]
    req_path.write_text(json.dumps(reqs) + "\n")
    pack_path = lane_dir / "evidence" / "pack.json"
    pack = json.loads(pack_path.read_bytes())
    trace_path = lane_dir / "agent_traceability.json"
    trace = json.loads(trace_path.read_bytes())
    trace_rows = {r["requirement_id"] for r in trace["requirements"]}
    missing = [f"REQ-{row}" for row in rows if f"REQ-{row}" not in trace_rows]
    if missing:
        trace["requirements"].extend({"requirement_id": rid, "linked_clauses": []} for rid in missing)
        trace_path.write_text(json.dumps(trace) + "\n")
    next(a for a in pack["artifacts"] if a["id"] == "requirements_artifact")["sha256"] = hashlib.sha256(req_path.read_bytes()).hexdigest()
    lane = lane_dir.name.removeprefix("real_migration_")
    entries, problems = packet_edges.expected_packet_entries(lane, lane_dir)
    assert not problems, problems
    pack_path.write_text(packet_edges.render(packet_edges.merge_entries(pack, entries)))
    return lane_dir
