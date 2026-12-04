#!/usr/bin/env python3
"""Fail-closed CI lane registration gate for top-level pytest files.

Every ``tests/test_*.py`` file must be selected by at least one pytest
invocation in a GitHub Actions workflow. The extractor deliberately treats an
unparseable or selective invocation as non-covering instead of guessing that a
test file executes.
"""
from __future__ import annotations

import argparse
import configparser
import json
import re
import shlex
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXEMPTIONS_NAME = "lane_registration_exemptions.json"
CONTROL_OPERATORS = {"&&", "||", ";", "|", "|&", "&", "(", ")", "<", ">", ">&", "<&"}
CONTROL_OPENERS = {"if", "for", "while", "until", "case", "select", "function"}
CONTROL_LEADING_WORDS = {"then", "do", "else", "elif"}
VALUE_OPTIONS = {
    "--basetemp",
    "--confcutdir",
    "--deselect",
    "--ignore",
    "--ignore-glob",
    "--import-mode",
    "--junitxml",
    "--junit-xml",
    "-k",
    "--log-file",
    "--log-level",
    "-m",
    "--maxfail",
    "-o",
    "--override-ini",
    "--rootdir",
    "--tb",
}
ZERO_OPTIONS = {
    "-q",
    "-qq",
    "-v",
    "-vv",
    "-x",
    "-s",
    "--continue-on-collection-errors",
    "--exitfirst",
    "--nf",
    "--new-first",
    "--ff",
    "--full-trace",
    "--no-header",
    "--quiet",
    "--showlocals",
    "--strict-markers",
    "--verbose",
}
SELECTIVE_OPTIONS = {"-k", "-m", "--deselect", "--ignore", "--ignore-glob"}
PYTHON_RE = re.compile(r"python(?:3(?:\.\d+)?)?")
ASSIGNMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*")
TEST_FILE_RE = re.compile(r"tests/test_[^/\\\s]+\.py(?:::.*)?")
YAML_KEY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")
YAML_BLOCK_KEY_RE = re.compile(
    r"^(?P<prefix>\s*(?:-\s+)?)(?P<key>[A-Za-z_][A-Za-z0-9_-]*)\s*:\s*"
    r"(?P<style>[|>])(?:[+-]?(?:[1-9][+-]?)?)?\s*(?:#.*)?$"
)
HEREDOC_DELIMITER_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


@dataclass
class Lane:
    workflow: str
    line: int
    command: str
    paths: list[str]
    selective: bool = False
    problems: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return bool(self.paths) and not self.selective and not self.problems

    def covers_file(self, relpath: str) -> bool:
        if not self.usable:
            return False
        for raw in self.paths:
            path = raw.split("::", 1)[0]
            path = path.removeprefix("./").rstrip("/")
            if path == relpath:
                return True
            if path in {"tests", "tests/"} or (path.startswith("tests/") and relpath.startswith(path + "/")):
                return True
        return False


@dataclass
class Exemption:
    path: str
    reason: str
    owner: str
    review_date: str


def leading_spaces(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def strip_comment(line: str) -> str:
    """Strip one YAML/shell comment while preserving quoted hash characters."""
    in_single = False
    in_double = False
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\" and in_double:
            escaped = True
            continue
        if char == "'" and not in_double:
            in_single = not in_single
            continue
        if char == '"' and not in_single:
            in_double = not in_double
            continue
        if char == "#" and not in_single and not in_double and (index == 0 or line[index - 1].isspace()):
            return line[:index]
    return line


def yaml_key(text: str) -> tuple[str, str] | None:
    match = YAML_KEY_RE.match(text)
    if match is None:
        return None
    return match.group(1), match.group(2)


def block_end(lines: list[str], start: int, key_column: int) -> int:
    """Return the first line outside a YAML block scalar."""
    index = start + 1
    content_indent: int | None = None
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        indent = leading_spaces(line)
        if indent <= key_column:
            break
        if content_indent is None:
            content_indent = indent
        if indent < content_indent:
            break
        index += 1
    return index


def yaml_block_content_lines(lines: list[str]) -> set[int]:
    """Find lines inside block scalars so their text is not parsed as YAML keys."""
    blocked: set[int] = set()
    index = 0
    while index < len(lines):
        match = YAML_BLOCK_KEY_RE.match(lines[index])
        if match is None:
            index += 1
            continue
        key_column = len(match.group("prefix"))
        end = block_end(lines, index, key_column)
        blocked.update(range(index + 1, end))
        index = end
    return blocked


def sequence_text(line: str, indent: int) -> tuple[str, int] | None:
    if indent >= len(line) or line[indent] != "-":
        return None
    if indent + 1 < len(line) and line[indent + 1] not in {" ", "\t"}:
        return None
    column = indent + 1
    while column < len(line) and line[column] == " ":
        column += 1
    return line[column:].rstrip(), column


def unquote_yaml_scalar(text: str) -> str | None:
    if not text:
        return ""
    if text.startswith("'"):
        if len(text) >= 2 and text.endswith("'"):
            return text[1:-1].replace("''", "'")
        return None
    if text.startswith('"'):
        if len(text) >= 2 and text.endswith('"'):
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                return None
            return value if isinstance(value, str) else None
        return None
    if "\t" in text:
        return None
    return text


def has_scalar_continuation(lines: list[str], start: int, key_column: int, blocked: set[int]) -> bool:
    for index in range(start, len(lines)):
        if index in blocked:
            continue
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        return leading_spaces(line) > key_column
    return False


def consume_run_block(
    lines: list[str],
    start: int,
    key_column: int,
) -> tuple[int, list[tuple[int, str]]]:
    end = block_end(lines, start, key_column)
    content_indent: int | None = None
    script_lines: list[tuple[int, str]] = []
    for index in range(start + 1, end):
        line = lines[index]
        if not line.strip():
            script_lines.append((index + 1, ""))
            continue
        indent = leading_spaces(line)
        if content_indent is None:
            content_indent = indent
        if indent < content_indent:
            continue
        script_lines.append((index + 1, line[content_indent:]))
    return end, script_lines


def executable_shell_scripts(text: str, workflow: str) -> tuple[list[list[tuple[int, str]]], list[str]]:
    """Extract independent shell scripts from ``run`` keys in job steps.

    This is a deliberately small YAML extraction layer, not a general YAML
    execution model. Unsupported scalar forms are ignored so they cannot become
    false-positive coverage evidence; missing coverage then fails closed. Each
    returned script preserves original line numbers and is analyzed separately
    because GitHub Actions executes each ``run`` step in a new shell.
    """
    lines = text.splitlines()
    scripts: list[list[tuple[int, str]]] = []
    diagnostics: list[str] = []
    blocked = yaml_block_content_lines(lines)

    in_jobs = False
    in_steps = False
    steps_indent = 0
    step_sequence_indent: int | None = None
    in_step = False
    step_key_column: int | None = None

    def end_steps() -> None:
        nonlocal in_steps, step_sequence_indent, in_step, step_key_column
        in_steps = False
        step_sequence_indent = None
        in_step = False
        step_key_column = None

    index = 0
    while index < len(lines):
        if index in blocked:
            index += 1
            continue
        raw_line = lines[index]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue

        indent = leading_spaces(raw_line)
        clean_line = strip_comment(raw_line).rstrip()
        content = clean_line[indent:]
        line_number = index + 1

        if indent == 0:
            in_jobs = content == "jobs:"
            end_steps()
            index += 1
            continue
        if not in_jobs:
            index += 1
            continue

        if in_steps and indent <= steps_indent:
            end_steps()
        if not in_steps and content == "steps:":
            in_steps = True
            steps_indent = indent
            step_sequence_indent = None
            in_step = False
            step_key_column = None
            index += 1
            continue
        if not in_steps:
            index += 1
            continue

        sequence = sequence_text(clean_line, indent)
        is_sequence_item = sequence is not None
        next_index: int | None = None

        if step_sequence_indent is None:
            if not is_sequence_item:
                index += 1
                continue
            step_sequence_indent = indent
            in_step = True
            step_key_column = None
        elif indent == step_sequence_indent and is_sequence_item:
            in_step = True
            step_key_column = None
        elif indent <= step_sequence_indent:
            in_step = False
            index += 1
            continue
        elif not in_step:
            index += 1
            continue

        if in_step:
            key_text: str | None = None
            key_column: int | None = None
            if indent == step_sequence_indent and is_sequence_item:
                assert sequence is not None
                key_text, key_column = sequence
            elif indent > step_sequence_indent:
                key_text, key_column = content, indent

            if key_text:
                parsed = yaml_key(key_text)
                if parsed is not None and key_column is not None:
                    key, value = parsed
                    if step_key_column is None:
                        step_key_column = key_column
                    value = value.strip()
                    if key_column == step_key_column and key == "run":
                        if value in {"|", "|-", "|+"}:
                            next_index, script_lines = consume_run_block(lines, index, key_column)
                            scripts.append(script_lines)
                        elif value.startswith("|") or value.startswith(">"):
                            diagnostics.append(
                                f"{workflow}:{line_number}: unsupported run block scalar form is not coverage evidence"
                            )
                            next_index = block_end(lines, index, key_column)
                        elif value:
                            if has_scalar_continuation(lines, index + 1, key_column, blocked):
                                diagnostics.append(
                                    f"{workflow}:{line_number}: multiline run scalar is not coverage evidence"
                                )
                            else:
                                scalar = unquote_yaml_scalar(value)
                                if scalar is None:
                                    diagnostics.append(
                                        f"{workflow}:{line_number}: unsupported quoted run scalar is not coverage evidence"
                                    )
                                else:
                                    scripts.append([(line_number, scalar)])
                    elif value.startswith("|") or value.startswith(">"):
                        next_index = block_end(lines, index, key_column)

        index = next_index if next_index is not None else index + 1

    return scripts, diagnostics


def shell_tokens(line: str) -> list[str] | None:
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)
    except ValueError:
        return None


def command_segments(tokens: list[str]) -> list[list[str]]:
    segments: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if token in CONTROL_OPERATORS:
            if current:
                segments.append(current)
                current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def strip_shell_prefix(segment: list[str]) -> list[str]:
    tokens = list(segment)
    while tokens:
        token = tokens[0]
        if ASSIGNMENT_RE.fullmatch(token) or token in {"env", "then", "do", "else", "elif", "time", "command"}:
            tokens.pop(0)
            continue
        break
    return tokens


def pytest_command_index(segment: list[str]) -> int | None:
    """Return the index just after ``pytest`` when pytest is the command."""
    if not segment:
        return None
    first = Path(segment[0]).name
    if PYTHON_RE.fullmatch(first) and len(segment) >= 3 and segment[1] == "-m" and segment[2] == "pytest":
        return 3
    if first == "pytest":
        return 1
    if first == "uv" and len(segment) >= 3 and segment[1] == "run" and segment[2] == "pytest":
        return 3
    return None


def parse_pytest_args(args: list[str]) -> tuple[list[str], bool, list[str]]:
    paths: list[str] = []
    selective = False
    problems: list[str] = []
    index = 0
    positional_only = False
    while index < len(args):
        token = args[index]
        if positional_only:
            paths.append(token)
            index += 1
            continue
        if token == "--":
            positional_only = True
            index += 1
            continue
        if token in VALUE_OPTIONS:
            if token in SELECTIVE_OPTIONS:
                selective = True
            if index + 1 >= len(args):
                problems.append(f"option {token} missing value")
                index += 1
            else:
                index += 2
            continue
        long_name = token.split("=", 1)[0]
        if token.startswith("--") and long_name in VALUE_OPTIONS and "=" in token:
            if long_name in SELECTIVE_OPTIONS:
                selective = True
            index += 1
            continue
        if token in {"--co", "--collect-only", "--lf", "--last-failed"}:
            selective = True
            index += 1
            continue
        if token in ZERO_OPTIONS:
            index += 1
            continue
        if token.startswith("-"):
            problems.append(f"unrecognized pytest option {token}")
            index += 1
            continue
        paths.append(token)
        index += 1
    return paths, selective, problems


def heredoc_delimiters(tokens: list[str]) -> tuple[list[tuple[str, bool]], bool]:
    delimiters: list[tuple[str, bool]] = []
    unsupported = False
    for index, token in enumerate(tokens[:-1]):
        if token != "<<":
            continue
        raw_delimiter = tokens[index + 1]
        strip_tabs = False
        delimiter = raw_delimiter
        if delimiter.startswith("-") and len(delimiter) > 1:
            strip_tabs = True
            delimiter = delimiter[1:]
        if not HEREDOC_DELIMITER_RE.fullmatch(delimiter):
            unsupported = True
            continue
        delimiters.append((delimiter, strip_tabs))
    return delimiters, unsupported


def shell_commands(script_lines: list[tuple[int, str]], workflow: str) -> tuple[list[tuple[int, str]], list[str]]:
    """Return physical shell commands while skipping heredoc bodies."""
    commands: list[tuple[int, str]] = []
    problems: list[str] = []
    active_heredocs: list[tuple[str, bool, int]] = []
    unsupported_heredoc = False
    buffer: str | None = None
    buffer_start = 0

    for line_number, raw_line in script_lines:
        if active_heredocs:
            delimiter, strip_tabs, _start = active_heredocs[0]
            candidate = raw_line.lstrip("\t") if strip_tabs else raw_line
            if candidate == delimiter:
                active_heredocs.pop(0)
            continue
        if unsupported_heredoc:
            continue

        line = strip_comment(raw_line)
        if buffer is None:
            buffer = line
            buffer_start = line_number
        else:
            buffer += line
        if buffer.rstrip().endswith("\\"):
            buffer = buffer.rstrip()[:-1]
            continue

        command = buffer
        buffer = None
        if command.strip():
            commands.append((buffer_start, command))
        tokens = shell_tokens(command)
        if tokens is not None:
            delimiters, unsupported = heredoc_delimiters(tokens)
            if unsupported:
                problems.append(f"{workflow}:{buffer_start}: unsupported dynamic heredoc delimiter")
                unsupported_heredoc = True
            active_heredocs.extend((delimiter, strip_tabs, buffer_start) for delimiter, strip_tabs in delimiters)

    if buffer is not None and buffer.strip():
        commands.append((buffer_start, buffer))
    for _delimiter, _strip_tabs, start in active_heredocs:
        problems.append(f"{workflow}:{start}: unclosed heredoc body")
    return commands, problems


def segment_has_control_opener(segment: list[str]) -> bool:
    tokens = list(segment)
    while tokens and tokens[0] in CONTROL_LEADING_WORDS:
        tokens.pop(0)
    return bool(tokens and tokens[0] in CONTROL_OPENERS)


def script_has_control_flow(script_lines: list[tuple[int, str]], workflow: str) -> bool:
    commands, _problems = shell_commands(script_lines, workflow)
    for _line_number, line in commands:
        tokens = shell_tokens(line)
        if tokens is None:
            continue
        if any(segment_has_control_opener(segment) for segment in command_segments(tokens)):
            return True
        if any(token in {"{", "}", "()"} for token in tokens):
            return True
    return False


def extract_lanes_from_script_lines(script_lines: list[tuple[int, str]], workflow: str) -> tuple[list[Lane], list[str]]:
    lanes: list[Lane] = []
    problems: list[str] = []
    commands, command_problems = shell_commands(script_lines, workflow)
    problems.extend(command_problems)
    for line_number, line in commands:
        tokens = shell_tokens(line)
        if tokens is None:
            if "pytest" in line:
                problems.append(f"{workflow}:{line_number}: shell quoting is not parseable")
            continue
        for segment in command_segments(tokens):
            command = strip_shell_prefix(segment)
            start = pytest_command_index(command)
            if start is None:
                continue
            paths, selective, parse_problems = parse_pytest_args(command[start:])
            test_paths = [normalize_test_path(path) for path in paths if normalize_test_path(path)]
            lane = Lane(
                workflow=workflow,
                line=line_number,
                command=" ".join(command),
                paths=test_paths,
                selective=selective,
                problems=parse_problems,
            )
            lanes.append(lane)
            for problem in parse_problems:
                problems.append(f"{workflow}:{line_number}: {problem}")
            if selective:
                problems.append(f"{workflow}:{line_number}: selective pytest invocation cannot prove file execution")
    return lanes, problems


def extract_lanes_from_text(text: str, workflow: str) -> tuple[list[Lane], list[str]]:
    script_lines = list(enumerate(text.splitlines(), 1))
    return extract_lanes_from_script_lines(script_lines, workflow)


def extract_lanes_from_workflow(text: str, workflow: str) -> tuple[list[Lane], list[str]]:
    scripts, structural_diagnostics = executable_shell_scripts(text, workflow)
    unsafe_workflow_addopts = workflow_has_unsafe_pytest_addopts(text)
    lanes: list[Lane] = []
    extraction_diagnostics = list(structural_diagnostics)
    for script_lines in scripts:
        script_lanes, script_problems = extract_lanes_from_script_lines(script_lines, workflow)
        if script_lanes and script_has_control_flow(script_lines, workflow):
            for lane in script_lanes:
                lane.problems.append("control-flow shell script cannot prove unconditional pytest execution")
                extraction_diagnostics.append(
                    f"{workflow}:{lane.line}: control-flow pytest invocation cannot prove file execution"
                )
        if script_lanes and script_has_pytest_addopts(script_lines):
            for lane in script_lanes:
                lane.problems.append("PYTEST_ADDOPTS in the shell script cannot be proven non-selective")
                extraction_diagnostics.append(
                    f"{workflow}:{lane.line}: PYTEST_ADDOPTS pytest invocation cannot prove file execution"
                )
        lanes.extend(script_lanes)
        extraction_diagnostics.extend(script_problems)
    if unsafe_workflow_addopts:
        for lane in lanes:
            lane.problems.append("workflow PYTEST_ADDOPTS cannot be proven non-selective")
        extraction_diagnostics.append(f"{workflow}: workflow PYTEST_ADDOPTS cannot prove file execution")
    return lanes, extraction_diagnostics


def normalize_test_path(raw: str) -> str | None:
    if "*" in raw or "$" in raw or "`" in raw:
        return None
    path = raw.split("::", 1)[0].removeprefix("./")
    if path in {"tests", "tests/"}:
        return "tests"
    if TEST_FILE_RE.fullmatch(raw):
        return path
    if raw.startswith("tests/") and Path(raw).suffix == "":
        return path
    return None


def scan_test_files(root: Path) -> list[str]:
    tests_dir = root / "tests"
    return sorted(f"tests/{path.name}" for path in tests_dir.glob("test_*.py") if path.is_file())


def addopts_are_safe(value: str) -> bool:
    if "$" in value or "`" in value:
        return False
    try:
        tokens = shlex.split(value)
    except ValueError:
        return False
    _paths, selective, problems = parse_pytest_args(tokens)
    return not selective and not problems


def workflow_has_unsafe_pytest_addopts(text: str) -> bool:
    lines = text.splitlines()
    blocked = yaml_block_content_lines(lines)
    for index, raw_line in enumerate(lines):
        if index in blocked:
            continue
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        clean = strip_comment(raw_line).rstrip()
        match = re.match(r"\s*PYTEST_ADDOPTS\s*:\s*(.*)$", clean)
        if match is None:
            if re.search(r"PYTEST_ADDOPTS\s*:", clean):
                return True
            continue
        scalar = unquote_yaml_scalar(match.group(1).strip())
        if scalar is None or (scalar.strip() and not addopts_are_safe(scalar)):
            return True
    return False


def script_has_pytest_addopts(script_lines: list[tuple[int, str]]) -> bool:
    for _line_number, raw_line in script_lines:
        line = strip_comment(raw_line)
        match = re.search(r"(?:^|\s)PYTEST_ADDOPTS=([^\s]+)", line)
        if match is not None and match.group(1) not in {"", "''", '\"\"'}:
            return True
    return False


def pytest_config_addopts(root: Path) -> list[str]:
    values: list[str] = []
    for name in ("pytest.ini", "tox.ini", "setup.cfg"):
        path = root / name
        if not path.exists():
            continue
        parser = configparser.ConfigParser()
        try:
            parser.read(path, encoding="utf-8")
        except (OSError, configparser.Error, UnicodeDecodeError):
            values.append("__unparseable__")
            continue
        if parser.has_section("pytest") and parser.has_option("pytest", "addopts"):
            values.append(parser.get("pytest", "addopts", raw=True))
        elif parser.has_section("tool:pytest") and parser.has_option("tool:pytest", "addopts"):
            values.append(parser.get("tool:pytest", "addopts", raw=True))
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
            values.append("__unparseable__")
        else:
            tool = data.get("tool", {})
            pytest_config = tool.get("pytest", {}) if isinstance(tool, dict) else {}
            options = pytest_config.get("ini_options", {}) if isinstance(pytest_config, dict) else {}
            value = options.get("addopts") if isinstance(options, dict) else None
            if isinstance(value, str):
                values.append(value)
            elif isinstance(value, list) and all(isinstance(item, str) for item in value):
                values.append(" ".join(shlex.quote(item) for item in value))
            elif value is not None:
                values.append("__unparseable__")
    return values


def load_exemptions(root: Path) -> tuple[list[Exemption], list[str]]:
    path = root / "tests" / EXEMPTIONS_NAME
    if not path.exists():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        return [], [f"{EXEMPTIONS_NAME}: not parseable as JSON ({type(error).__name__})"]
    if not isinstance(data, list):
        return [], [f"{EXEMPTIONS_NAME}: expected a list"]
    exemptions: list[Exemption] = []
    problems: list[str] = []
    seen: set[str] = set()
    for index, entry in enumerate(data):
        label = f"{EXEMPTIONS_NAME}[{index}]"
        if not isinstance(entry, dict) or set(entry) != {"path", "reason", "owner", "review_date"}:
            problems.append(f"{label}: exact fields path, reason, owner, review_date are required")
            continue
        values = {key: entry.get(key) for key in ("path", "reason", "owner", "review_date")}
        if not all(isinstance(value, str) and value.strip() for value in values.values()):
            problems.append(f"{label}: all fields must be non-empty strings")
            continue
        if not re.fullmatch(r"tests/test_[^/\\\s]+\.py", values["path"]):
            problems.append(f"{label}: path must be one exact tests/test_*.py file")
            continue
        try:
            review_date = date.fromisoformat(values["review_date"])
        except ValueError:
            problems.append(f"{label}: review_date must be ISO YYYY-MM-DD")
            continue
        if review_date < date.today():
            problems.append(f"{label}: review_date has expired")
            continue
        if values["path"] in seen:
            problems.append(f"{label}: duplicate exemption path")
            continue
        seen.add(values["path"])
        exemptions.append(Exemption(**values))
    return exemptions, problems


def evaluate_repo(root: Path) -> dict:
    root = root.resolve()
    workflows = sorted((root / ".github" / "workflows").glob("*.yml")) + sorted(
        (root / ".github" / "workflows").glob("*.yaml")
    )
    lanes: list[Lane] = []
    problems: list[str] = []
    extraction_diagnostics: list[str] = []
    if not workflows:
        problems.append("no GitHub Actions workflow files found")
    if not (root / "tests").is_dir():
        problems.append("tests directory does not exist")
    for workflow in workflows:
        try:
            text = workflow.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            problems.append(f"{workflow.name}: unreadable ({type(error).__name__})")
            continue
        extracted, extraction_problems = extract_lanes_from_workflow(text, workflow.name)
        lanes.extend(extracted)
        extraction_diagnostics.extend(extraction_problems)

    for value in pytest_config_addopts(root):
        if value == "__unparseable__" or (value.strip() and not addopts_are_safe(value)):
            problems.append("pytest configuration addopts cannot be proven non-selective")

    test_files = scan_test_files(root)
    exemptions, exemption_problems = load_exemptions(root)
    problems.extend(exemption_problems)
    exemption_paths = {exemption.path for exemption in exemptions}
    test_file_set = set(test_files)
    for exemption in exemptions:
        if exemption.path not in test_file_set:
            problems.append(f"{EXEMPTIONS_NAME}: {exemption.path} does not exist")

    usable_lanes = [lane for lane in lanes if lane.usable]
    uncovered = []
    exempted = []
    for relpath in test_files:
        if any(lane.covers_file(relpath) for lane in usable_lanes):
            continue
        if relpath in exemption_paths:
            exempted.append(relpath)
        else:
            uncovered.append(relpath)
    for exemption in exemptions:
        if exemption.path not in exempted and exemption.path in test_file_set:
            problems.append(f"{EXEMPTIONS_NAME}: {exemption.path} is stale because the file is already covered")

    return {
        "test_files": len(test_files),
        "pytest_invocations": len(lanes),
        "usable_lanes": len(usable_lanes),
        "exemptions": len(exemptions),
        "exempted_uncovered": sorted(exempted),
        "uncovered": uncovered,
        "problems": sorted(set(problems)),
        "diagnostics": sorted(set(extraction_diagnostics)),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--json", action="store_true", help="emit a machine-readable coverage report")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = evaluate_repo(args.repo_root)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    for problem in report["problems"]:
        print(f"lane registration problem: {problem}", file=sys.stderr)
    if report["uncovered"]:
        print("lane registration gate: uncovered pytest files:", file=sys.stderr)
        for path in report["uncovered"]:
            print(f"  {path}", file=sys.stderr)
    if report["uncovered"] or report["problems"]:
        return 1
    print(
        "lane registration gate ok: "
        f"{report['test_files']} files covered across {report['usable_lanes']} usable pytest lanes "
        f"({report['exemptions']} exemptions)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
