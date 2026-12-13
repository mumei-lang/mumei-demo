"""Replay channel-neutral human answers and close an I1 intake session."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

import evidence_containment as ec
import human_intake as hi
import human_intake_channel as channel
import human_intake_wizard as wizard
import release_decision_sheet as release
import verify_scored_sheet_provenance as provenance

TRANSCRIPT_SCHEMA = "mumei-demo.human-intake-answer-transcript/v0"
TRANSCRIPT = "completion-transcript.json"
TRANSPORT = "completion-github-transport.json"
SHEET = hi.COMPLETION_SHEET_FILENAME
REPORT = "completion-validator-report.json"
ATTESTATION = "completion-attestation.json"
PUBLIC_COMMENT_CHANNELS = {"github-issue-comment", "github-pr-comment"}
PRIVATE_WORKFLOWS = {"track-a", "t7c2"}


class IntakeError(ValueError):
    pass


def _write(session, name, data):
    ec.write_bytes_once_or_identical(session / name, data, private=True)


def _read(path, limit=hi.MAX_RAW_BYTES, *, allow_empty=False):
    if path == "-":
        data = sys.stdin.buffer.read(limit + 1)
    else:
        source = Path(path)
        if ".." in source.parts or ec.read_source_problem(source) or source.stat().st_size > limit:
            raise IntakeError("input file is not a contained regular file within the byte limit")
        data = ec.closed_read_bytes(source)
    if len(data) > limit or not (allow_empty or data):
        raise IntakeError("input is empty or exceeds the byte limit")
    return data


def _json(raw):
    try:
        obj = hi.strict_json_bytes(raw)
        hi.canonical_bytes(obj)
        return obj
    except (ValueError, RecursionError, UnicodeError) as exc:
        raise IntakeError("input must be strict UTF-8 JSON") from exc


def _output(result):
    print(json.dumps(result, sort_keys=True))
    return 0


def _load(args):
    common_paths = [args.session_dir, args.template, *args.input_artifact]
    if args.evidence_root:
        common_paths.append(args.evidence_root)
    if any(".." in Path(path).parts for path in common_paths):
        raise IntakeError("parent-directory traversal is refused")
    state, context, problems = wizard._load_verified_session_state(args)
    if problems:
        raise IntakeError("wizard session or its pinned inputs failed verification")
    session = Path(args.session_dir).absolute()
    challenge = context["challenge"]
    driver = context["driver"]
    verified, digest, problems = wizard.load_and_verify_challenge(session, driver, state["cohort_binding_sha256"])
    if problems or verified != challenge or digest != state["challenge_sha256"]:
        raise IntakeError("challenge failed verification")
    if args.channel in PUBLIC_COMMENT_CHANNELS and driver["workflow"] in PRIVATE_WORKFLOWS:
        raise IntakeError("GitHub comment channels are refused for private Track A and T7 C2 intake")
    if (
        args.channel in PUBLIC_COMMENT_CHANNELS and driver["workflow"] == hi.RELEASE_DECISION
        and not args.allow_public_release_comments
    ):
        raise IntakeError("public release intake requires explicit --allow-public-release-comments confirmation")
    if driver["workflow"] != hi.RELEASE_DECISION and (
        wizard.validate_pristine_template(driver, context["template_obj"]) or wizard.validate_input_coverage(
            driver, context["template_obj"], context["input_objects"],
        )
    ):
        raise IntakeError("session requires a pristine template and exact input coverage")
    if driver["workflow"] == "t7c2":
        template = context["template_obj"]
        if (
            set(template) != {
                "schema", "preregistration", "reviewer_id", "reviewer_is_independent_human",
                "not_packet_author_attestation", "verdicts",
            }
            or template["preregistration"] != wizard._t7.PREREGISTRATION_DOC
            or any(set(row) != {"packet_id", "verdict", "duration_seconds", "rationale", "external_reference"}
                   for row in template["verdicts"])
        ):
            raise IntakeError("T7 C2 requires the closed-world verdict template")
    if driver["workflow"] in PRIVATE_WORKFLOWS and driver["review_stage"] != "unblinded-adjudication" and any(
        wizard.blinding_spoiler_problems(obj, "reviewer input")
        for obj in [context["template_obj"], *context["input_objects"]]
    ):
        raise IntakeError("blinded question inputs contain private coordinator fields")
    return session, state, context


def _question_set_digest(state):
    return hi.sha256_hex(hi.canonical_bytes({
        "challenge_sha256": state["challenge_sha256"],
        "cohort_binding_sha256": state["cohort_binding_sha256"],
        "question_plan_version": state["question_plan_version"],
        "question_driver_sha256": hi.sha256_hex(ec.closed_read_bytes(Path(wizard.__file__))),
    }))


def _next_question(context, answers):
    return wizard._first_unanswered_lazy(
        context["driver"], context["template_obj"], context["packet_context"], answers,
    )


def _new_transcript(state):
    return {
        "schema": TRANSCRIPT_SCHEMA,
        "question_set_sha256": _question_set_digest(state),
        "generated_at_utc": hi.now_utc(),
        "answers": [],
    }


def _replay(raw, state, context, *, complete):
    obj = _json(raw)
    if not isinstance(obj, dict) or set(obj) != {"schema", "question_set_sha256", "generated_at_utc", "answers"}:
        raise IntakeError("unexpected transcript fields")
    if obj["schema"] != TRANSCRIPT_SCHEMA or obj["question_set_sha256"] != _question_set_digest(state):
        raise IntakeError("transcript schema or question-set digest does not match this session")
    generated = hi.parse_strict_timestamp(obj["generated_at_utc"])
    issued = hi.parse_strict_timestamp(context["challenge"]["issued_at_utc"])
    if generated is None or not issued <= generated <= wizard._now_dt():
        raise IntakeError("transcript generation time must be between challenge issuance and now")
    if not isinstance(obj["answers"], list):
        raise IntakeError("transcript answers must be an ordered list")
    answers = {}
    for index, pair in enumerate(obj["answers"]):
        if not isinstance(pair, dict) or set(pair) != {"question_id", "answer"}:
            raise IntakeError(f"invalid answer fields at position {index}")
        question = _next_question(context, answers)
        if question is None or pair["question_id"] != question["question_id"]:
            raise IntakeError(f"unexpected, duplicate or out-of-order question at position {index}")
        value, problem = wizard.parse_answer_value(question, pair["answer"])
        if problem or wizard._range_problems(question, value):
            raise IntakeError(f"invalid answer for {question['question_id']}")
        if wizard._is_identity_question(question["question_id"]) and value != context["challenge"]["reviewer_pseudonym"]:
            raise IntakeError("answer does not match the challenge reviewer pseudonym")
        answers[question["question_id"]] = {"kind": "value", "value": value}
    next_question = _next_question(context, answers)
    if complete and next_question is not None:
        raise IntakeError(f"missing answer for {next_question['question_id']}")
    return obj["generated_at_utc"], answers, next_question


def cmd_question(args):
    _, state, context = _load(args)
    timestamp = hi.now_utc()
    if args.transcript:
        timestamp, _, question = _replay(_read(args.transcript), state, context, complete=False)
    else:
        question = _next_question(context, {})
    return _output({
        "status": "question" if question else "ready_to_validate",
        "schema": TRANSCRIPT_SCHEMA,
        "question_set_sha256": _question_set_digest(state),
        "generated_at_utc": timestamp,
        "question": None if question is None else {
            key: question[key] for key in ("question_id", "input_kind", "prompt", "enum_values", "control_only")
        },
    })


def cmd_answer(args):
    _, state, context = _load(args)
    if args.transcript == args.answer_file == "-":
        raise IntakeError("stdin cannot carry both the transcript and an answer")
    if args.transcript:
        raw = _read(args.transcript)
        _, _, question = _replay(raw, state, context, complete=False)
        obj = _json(raw)
    else:
        obj = _new_transcript(state)
        question = _next_question(context, {})
    if question is None or args.question_id != question["question_id"]:
        raise IntakeError("answer must address the current question")
    literal = _read(args.answer_file, allow_empty=True).decode("utf-8").removesuffix("\n")
    obj["answers"].append({"question_id": args.question_id, "answer": literal})
    raw = hi.canonical_bytes(obj)
    if len(raw) > hi.MAX_RAW_BYTES:
        raise IntakeError("transcript exceeds the byte limit")
    _replay(raw, state, context, complete=False)
    sys.stdout.write(raw.decode("utf-8"))
    return 0


def cmd_export(args):
    session, state, context = _load(args)
    if _next_question(context, state["answers"]) is not None:
        raise IntakeError("terminal wizard still has unanswered questions")
    if state["draft_generated_at_utc"] is None:
        raise IntakeError("run wizard finish before exporting terminal answers")
    if wizard.recompute_state_projection(session, state)[1]:
        raise IntakeError("wizard draft does not match its recorded state")
    pairs = []
    for question in wizard.active_question_plan(
        context["driver"], context["template_obj"], context["packet_context"], state["answers"],
    ):
        qid = question["question_id"]
        value = state["answers"][qid]["value"]
        literal = value if isinstance(value, str) else json.dumps(value, allow_nan=False)
        pairs.append({"question_id": qid, "answer": literal})
    raw = hi.canonical_bytes({
        "schema": TRANSCRIPT_SCHEMA,
        "question_set_sha256": _question_set_digest(state),
        "generated_at_utc": state["draft_generated_at_utc"],
        "answers": pairs,
    })
    if len(raw) > hi.MAX_RAW_BYTES:
        raise IntakeError("terminal transcript exceeds the byte limit")
    _, sheet, _ = _build_sheet(raw, state, context, args)
    if hi.sha256_hex(sheet) != state["draft_sha256"]:
        raise IntakeError("transcript does not reproduce the terminal wizard draft")
    _write(session, "wizard-answer-transcript.json", raw)
    return _output({"status": "transcript_exported", "file": "wizard-answer-transcript.json", "sha256": hi.sha256_hex(raw)})


def _build_sheet(raw, state, context, args):
    timestamp, answers, _ = _replay(raw, state, context, complete=True)
    driver = context["driver"]
    doc, problems = wizard.build_canonical_sheet(driver, context["template_obj"], answers, timestamp)
    if problems:
        raise IntakeError("canonical sheet construction failed")
    problems, scope = wizard.validate_generated_sheet(driver, doc, context["packet_context"], args.evidence_root)
    if problems:
        detail = f": {problems[0]}" if scope == wizard.SCOPE_RELEASE else ""
        raise IntakeError(f"canonical sheet failed {scope}{detail}")
    identity_key = wizard.sheet_identity_key(driver)
    if doc.get(identity_key) is not None and doc.get(identity_key) != context["challenge"]["reviewer_pseudonym"]:
        raise IntakeError("completed sheet must identify the challenged respondent")
    sheet = wizard.canonical_sheet_bytes(doc)
    if len(sheet) > hi.MAX_RAW_BYTES:
        raise IntakeError("canonical sheet exceeds the byte limit")
    return doc, sheet, scope


def _private_artifact(directory, name):
    raw = _read(str(Path(directory) / name), limit=16 * hi.MAX_RAW_BYTES)
    doc = _json(raw)
    if not isinstance(doc, dict):
        raise IntakeError("private validation artifact must be a JSON object")
    return doc, raw


def _require_packet_pins(context, manifest, digest_field):
    entries = manifest.get("packets")
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise IntakeError("private manifest packet entries are invalid")
    actual = dict(zip(
        (p["packet_id"] for p in context["input_objects"]), context["input_sha256s"], strict=True,
    ))
    expected = {p["packet_id"]: p[digest_field] for p in entries}
    if len(entries) != len(actual) or expected != actual:
        raise IntakeError("private manifest does not pin the exact reviewer input packets")


def _fixed_report(args, context, doc, sheet, scope):
    driver = context["driver"]
    workflow = driver["workflow"]
    pins = {}
    if workflow in PRIVATE_WORKFLOWS:
        if not args.private_coordinator_dir:
            raise IntakeError("private coordinator validation requires --private-coordinator-dir")
        directory = args.private_coordinator_dir
        manifest, manifest_raw = _private_artifact(directory, "manifest.json")
        key, key_raw = _private_artifact(directory, "answer-key.json")
        manifest_sha, key_sha = hi.sha256_hex(manifest_raw), hi.sha256_hex(key_raw)
        pins.update(manifest_sha256=manifest_sha, answer_key_sha256=key_sha)
        scope = "private-coordinator"
        if workflow == "t7c2":
            validator = wizard._t7
            cohort_sha = manifest.get("cohort_file_sha256")
            if (
                manifest.get("cohort_source") != "external_cohort_file"
                or key.get("cohort_source") != "external_cohort_file"
                or not isinstance(cohort_sha, str) or not hi.SHA256_RE.fullmatch(cohort_sha)
            ):
                raise IntakeError("T7 C2 validation requires a pinned external private cohort")
            pins["cohort_file_sha256"] = cohort_sha
            _require_packet_pins(context, manifest, "sha256")
            result = validator.score_reviewer_verdicts(
                manifest=manifest, answer_key=key, verdict_sheets=[doc],
                manifest_sha256=manifest_sha, answer_key_sha256=key_sha,
                verdict_sheet_sha256s=[hi.sha256_hex(sheet)],
            )
            problems = result["problems"]
        else:
            validator = wizard._ta
            problems = validator.validate_cross_manifest_answer(manifest, key, key_raw)
            if problems:
                raise IntakeError("private Track A coordinator inputs failed validation")
            _require_packet_pins(context, manifest, "packet_sha256")
            if driver["review_stage"] == "blinded":
                problems = validator.validate_blinded_sheet(doc, manifest)
            else:
                if not args.prior_session_dir:
                    raise IntakeError("Track A stage 2 requires --prior-session-dir")
                problems = wizard.verify_track_a_prior_stage(
                    driver, context["challenge"], context["template_obj"], args.prior_session_dir,
                )
                if problems:
                    raise IntakeError("private Track A prior-stage binding failed")
                prior, prior_raw = _private_artifact(args.prior_session_dir, "sealed-sheet.json")
                prior_sha = hi.sha256_hex(prior_raw)
                pins["prior_blinded_sheet_sha256"] = prior_sha
                prior_binding = provenance.verify_sheet_provenance(
                    sheet_bytes=prior_raw, session_dir=Path(args.prior_session_dir),
                )
                if prior_binding["verdict"] != "bound":
                    raise IntakeError("Track A stage 2 requires a verified sealed stage 1 chain")
                if doc.get("blinded_verdicts_sha256") != prior_sha or doc.get("manifest_sha256") != manifest_sha:
                    raise IntakeError("Track A stage 2 pins do not match the private validation inputs")
                problems = validator.validate_blinded_sheet(prior, manifest)
                problems += validator.validate_adjudication_sheet(doc, manifest, key)
                if prior.get("reviewer_id") != doc.get("reviewer_id"):
                    problems.append("reviewer mismatch")
                if not problems:
                    problems = validator.validate_adjudication_blinded_carryover(doc, prior, "stage 2")
        if problems:
            raise IntakeError("canonical sheet failed private coordinator validation")
    else:
        if args.private_coordinator_dir or args.prior_session_dir:
            raise IntakeError("private coordinator inputs are only for Track A and T7 C2")
        if workflow == hi.RELEASE_DECISION:
            validator = release
            pins["release_packet_sha256"] = hi.sha256_hex(context["packet_context"]["release_packet_raw"])
        else:
            validator = wizard.POSITIVE_CONTROL_MODULES[driver["template_schema"]]
    pins["input_artifact_sha256s"] = sorted(context["input_sha256s"])
    return {
        "outcome": "valid",
        "problems": [],
        "scope": scope,
        "workflow": workflow,
        "review_stage": driver["review_stage"],
        "subject_sha256": hi.sha256_hex(sheet),
        "validator_name": validator.__name__,
        "validator_script_sha256": hi.sha256_hex(ec.closed_read_bytes(Path(validator.__file__))),
        "input_pins": pins,
        "boundary": hi.BOUNDARY,
    }


def _i1(session, *argv):
    args = hi.build_parser().parse_args([argv[0], "--session-dir", str(session), *argv[1:]])
    with contextlib.redirect_stdout(io.StringIO()) as output:
        rc = args.func(args)
    if rc:
        raise IntakeError(f"I1 {argv[0]} refused the operation; inspect the private session with I1 status")
    return json.loads(output.getvalue())


def _capture(session, args, purpose, filename, notes):
    method = {
        "manual-terminal": "direct-entry",
        "ai-agent-relay": "agent-transcription",
        "devin-chat": "copy-paste-human",
        "github-pr-comment": "platform-export",
        "github-issue-comment": "platform-export",
    }.get(args.channel, "file-receive")
    relay = []
    if args.channel in ("ai-agent-relay", "devin-chat"):
        relay = [
            "--mediated", "--mediator-type", "ai-agent", "--mediator-identity", args.mediator_identity,
            "--mediation-description", "Operator-declared relay of explicit respondent input",
        ]
    return _i1(
        session, "capture", "--purpose", purpose, "--raw-file", str(session / filename),
        "--channel", args.channel, "--capture-method", method, "--notes", notes, *relay,
    )


def _check_relay(args):
    if args.channel in ("ai-agent-relay", "devin-chat") and not args.mediator_identity:
        raise IntakeError("agent and chat relays require --mediator-identity")


def _transcript_capture_note(raw, transport):
    return f"Deterministic replay of transcript sha256={hi.sha256_hex(raw)}; transport sha256={hi.sha256_hex(transport)}"


def cmd_prepare(args):
    session, state, context = _load(args)
    _check_relay(args)
    transport = _read(args.transcript)
    raw = transport
    if args.channel in PUBLIC_COMMENT_CHANNELS:
        raw, _, problems = channel.extract_transcript_content("github-comment-body-json-string-v0", transport)
        if problems:
            raise IntakeError("GitHub transport must be an API comment object with a strict transcript body")
    doc, sheet, scope = _build_sheet(raw, state, context, args)
    report = _fixed_report(args, context, doc, sheet, scope)
    if args.channel in PUBLIC_COMMENT_CHANNELS:
        _write(session, TRANSPORT, transport)
    _write(session, TRANSCRIPT, raw)
    _write(session, SHEET, sheet)
    _write(session, REPORT, hi.canonical_bytes(report))
    answer = _capture(session, args, "judgment-answer", SHEET, _transcript_capture_note(raw, transport))
    validation = _i1(
        session, "record-validation", "--sheet", SHEET, "--validator-report", str(session / REPORT),
        "--validator-name", report["validator_name"], "--validator-script-sha256", report["validator_script_sha256"],
    )
    return _output({
        **_i1(session, "present", "--sheet", SHEET, "--validation-index", str(validation["validation_index"])),
        "answer_capture_index": answer["capture_index"],
        "validation_index": validation["validation_index"],
        "validation_scope": report["scope"],
    })


def cmd_attest(args):
    session, state, context = _load(args)
    _check_relay(args)
    raw = _read(str(session / TRANSCRIPT))
    doc, sheet, scope = _build_sheet(raw, state, context, args)
    report = _fixed_report(args, context, doc, sheet, scope)
    expected_report = hi.canonical_bytes(report)
    if _read(str(session / SHEET)) != sheet or _read(str(session / REPORT)) != expected_report:
        raise IntakeError("prepared sheet or fixed validator report differs from replay")
    artifacts, challenge, error = hi._load_valid_challenge(session)
    if error or hi.session_integrity_problems(artifacts, challenge):
        raise IntakeError("I1 session evidence failed integrity checks")
    validations, _ = hi.session_bound_validations(artifacts, challenge)
    selected = next((entry for entry in validations if entry["obj"]["validation_index"] == args.validation_index), None)
    if selected is None or any(selected["obj"][field] != value for field, value in {
        "validator_name": report["validator_name"],
        "validator_script_sha256": report["validator_script_sha256"],
        "validator_report_sha256": hi.sha256_hex(expected_report),
        "subject_sha256": report["subject_sha256"],
        "outcome": "valid",
        "problems": [],
    }.items()):
        raise IntakeError("selected validation does not match the fixed validator replay")
    captures, _ = hi.session_bound_captures(artifacts, challenge)
    answer = next((entry["obj"] for entry in captures if entry["obj"]["capture_index"] == args.answer_capture_index), None)
    if answer is None or answer["purpose"] != "judgment-answer" or answer["raw_content_sha256"] != report["subject_sha256"]:
        raise IntakeError("selected answer capture does not match the replayed sheet")
    transport = raw
    if answer["channel"] in PUBLIC_COMMENT_CHANNELS:
        if context["driver"]["workflow"] in PRIVATE_WORKFLOWS:
            raise IntakeError("private workflow has a public answer capture")
        transport = _read(str(session / TRANSPORT))
        content, _, problems = channel.extract_transcript_content("github-comment-body-json-string-v0", transport)
        if problems or content != raw:
            raise IntakeError("GitHub transport does not match the retained transcript")
    if answer["channel_actor"]["notes"] != _transcript_capture_note(raw, transport):
        raise IntakeError("selected answer capture does not bind the retained transcript")
    statement_raw = _read(args.statement_file, limit=hi.MAX_RAW_BYTES if args.channel in PUBLIC_COMMENT_CHANNELS else 512)
    statement_transport = statement_raw
    if args.channel in PUBLIC_COMMENT_CHANNELS:
        statement_raw, _, problems = channel.extract_transcript_content("github-comment-body-json-string-v0", statement_raw)
        if problems:
            raise IntakeError("GitHub attestation transport must be an API comment object")
    if len(statement_raw) > 512:
        raise IntakeError("respondent statement exceeds the byte limit")
    statement = statement_raw.decode("utf-8").removesuffix("\n")
    parts = statement.split()
    if len(parts) != 7 or not parts[6].startswith("independence="):
        raise IntakeError("expected the exact respondent statement shown at presentation")
    attestation = {
        "schema": hi.BOUND_ATTESTATION_SCHEMA,
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "challenge_nonce": challenge["challenge_nonce"],
        "canonical_sheet_sha256": report["subject_sha256"],
        "validation_sha256": selected["sha256"],
        "validation_outcome": "valid",
        "self_declared_role": parts[5].removesuffix(";"),
        "self_declared_independence": parts[6].removeprefix("independence="),
        "statement": statement,
    }
    if hi.validate_attestation_object(attestation):
        raise IntakeError("respondent statement does not match the presented sheet, nonce, and validation")
    if args.channel in PUBLIC_COMMENT_CHANNELS:
        _write(session, "completion-github-attestation-transport.json", statement_transport)
    _write(session, ATTESTATION, hi.canonical_bytes(attestation))
    captured = _capture(
        session, args, "attestation", ATTESTATION,
        f"Explicit respondent statement; transport sha256={hi.sha256_hex(statement_transport)}",
    )
    return _output(_i1(
        session, "seal", "--sheet", SHEET, "--answer-capture-index", str(args.answer_capture_index),
        "--validation-index", str(args.validation_index),
        "--attestation-capture-index", str(captured["capture_index"]),
    ))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="human_intake_completion.py",
        description=(
            "Replay human answers and record a digest-bound intake attestation. "
            "Public GitHub release intake requires --allow-public-release-comments."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, handler in (
        ("question", cmd_question), ("answer", cmd_answer), ("export", cmd_export),
        ("prepare", cmd_prepare), ("attest", cmd_attest),
    ):
        sub = subparsers.add_parser(name)
        sub.add_argument("--session-dir", required=True)
        sub.add_argument("--template", required=True)
        sub.add_argument("--input-artifact", required=True, action="append")
        sub.add_argument("--evidence-root")
        sub.add_argument("--channel", required=True, choices=hi.CHANNELS)
        sub.add_argument(
            "--allow-public-release-comments", action="store_true",
            help="confirm release transcript/statement content is cleared for public GitHub comments",
        )
        if name in ("question", "answer", "prepare"):
            sub.add_argument("--transcript", required=name == "prepare")
        if name == "answer":
            sub.add_argument("--question-id", required=True)
            sub.add_argument("--answer-file", required=True)
        if name in ("prepare", "attest"):
            sub.add_argument("--private-coordinator-dir")
            sub.add_argument("--prior-session-dir")
            sub.add_argument("--mediator-identity")
        if name == "attest":
            sub.add_argument("--statement-file", required=True)
            sub.add_argument("--answer-capture-index", required=True, type=int)
            sub.add_argument("--validation-index", required=True, type=int)
        sub.set_defaults(func=handler)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except IntakeError as exc:
        return hi.fail(str(exc))
    except (OSError, ec.UntrustedSourceRefused, ec.SymlinkTargetRefused, ec.OverwriteConflict):
        return hi.fail("private input or output failed containment or write-once checks")
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, RecursionError):
        return hi.fail("intake input or validator data has an invalid structure")


if __name__ == "__main__":
    raise SystemExit(main())
