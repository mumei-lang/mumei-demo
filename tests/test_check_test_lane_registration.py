"""Negative-heavy tests for the CI pytest lane registration gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_test_lane_registration as lanes  # noqa: E402


def make_repo(root: Path, workflow: str, test_names: list[str]) -> None:
    workflow_dir = root / ".github" / "workflows"
    workflow_dir.mkdir(parents=True)
    document = "jobs:\n  test:\n    steps:\n" + "".join(f"      {line}\n" for line in workflow.splitlines())
    (workflow_dir / "ci.yml").write_text(document, encoding="utf-8")
    tests = root / "tests"
    tests.mkdir()
    for name in test_names:
        (tests / name).write_text("def test_placeholder():\n    pass\n", encoding="utf-8")


class TestExtraction:
    def test_exact_file_and_nodeid_are_extracted(self) -> None:
        extracted, problems = lanes.extract_lanes_from_text(
            "python3 -m pytest tests/test_one.py::TestX::test_y -q\n", "ci.yml"
        )
        assert problems == []
        assert extracted[0].paths == ["tests/test_one.py"]
        assert extracted[0].covers_file("tests/test_one.py")
        assert not extracted[0].covers_file("tests/test_other.py")

    def test_tests_directory_covers_top_level_test_files(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text("python -m pytest tests -q\n", "ci.yml")
        assert extracted[0].covers_file("tests/test_one.py")

    def test_multiple_files_in_one_invocation_are_extracted(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "python -m pytest tests/test_one.py tests/test_two.py -q\n", "ci.yml"
        )
        assert extracted[0].paths == ["tests/test_one.py", "tests/test_two.py"]

    def test_backslash_continuation_is_joined(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "python -m pytest \\\n  tests/test_one.py -q\n", "ci.yml"
        )
        assert extracted[0].paths == ["tests/test_one.py"]

    def test_commented_invocation_is_not_execution_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "# python3 -m pytest tests/test_commented.py -q\n"
            "  # python3 -m pytest tests/test_indented.py -q\n",
            "ci.yml",
        )
        assert extracted == []

    def test_echoed_invocation_is_not_execution_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "echo python3 -m pytest tests/test_fake.py -q\n", "ci.yml"
        )
        assert extracted == []

    def test_colon_prefixed_shell_word_is_not_yaml_key_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "not_a_yaml_key: python3 -m pytest tests/test_fake.py -q\n", "ci.yml"
        )
        assert extracted == []

    def test_pip_installing_pytest_is_not_a_lane(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "python3 -m pip install pytest cryptography\n", "ci.yml"
        )
        assert extracted == []

    def test_ignore_is_conservatively_non_covering_and_junitxml_is_not_positional(self) -> None:
        extracted, problems = lanes.extract_lanes_from_text(
            "python3 -m pytest tests --ignore tests/test_hidden.py --junitxml reports/out.xml -q\n",
            "ci.yml",
        )
        assert any("selective pytest" in problem for problem in problems)
        assert extracted[0].paths == ["tests"]
        assert extracted[0].usable is False
        assert "tests/test_hidden.py" not in extracted[0].paths

    def test_k_and_m_invocations_do_not_prove_file_execution(self) -> None:
        for selector in ("-k slow", "-m unit"):
            extracted, problems = lanes.extract_lanes_from_text(
                f"python3 -m pytest tests/test_one.py {selector} -q\n", "ci.yml"
            )
            assert extracted[0].usable is False
            assert any("selective pytest" in problem for problem in problems)

    def test_unknown_pytest_option_fails_closed(self) -> None:
        extracted, problems = lanes.extract_lanes_from_text(
            "python3 -m pytest tests/test_one.py --future-flag\n", "ci.yml"
        )
        assert extracted[0].usable is False
        assert any("unrecognized pytest option" in problem for problem in problems)

    def test_glob_or_shell_expansion_is_not_exact_file_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text(
            "python3 -m pytest 'tests/test_*.py' -q\npython3 -m pytest tests/${{ matrix.name }}.py -q\n",
            "ci.yml",
        )
        assert all(not lane.paths for lane in extracted)

    def test_uv_run_pytest_is_extracted(self) -> None:
        extracted, _ = lanes.extract_lanes_from_text("uv run pytest tests/test_one.py -q\n", "ci.yml")
        assert extracted[0].paths == ["tests/test_one.py"]

    def test_last_failed_is_selective_not_coverage(self) -> None:
        extracted, problems = lanes.extract_lanes_from_text(
            "python3 -m pytest tests/test_one.py --lf -q\n", "ci.yml"
        )
        assert extracted[0].usable is False
        assert any("selective pytest" in problem for problem in problems)


class TestWorkflowStructure:
    def workflow(self, body: str) -> str:
        return "name: ci\njobs:\n  test:\n    steps:\n" + body

    def test_literal_run_block_is_extracted(self) -> None:
        extracted, problems = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - name: run tests\n"
                "        run: |\n"
                "          echo setup\n"
                "          python3 -m pytest tests/test_one.py -q\n"
            ),
            "ci.yml",
        )
        assert problems == []
        assert extracted[0].paths == ["tests/test_one.py"]

    def test_composite_action_input_is_not_execution_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - uses: example/action@pin\n"
                "        with:\n"
                "          check_command: |\n"
                "            python3 -m pytest tests/test_opaque.py -q\n"
                "      - run: python3 -m pytest tests/test_direct.py -q\n"
            ),
            "ci.yml",
        )
        assert [path for lane in extracted for path in lane.paths] == ["tests/test_direct.py"]

    def test_nested_with_run_key_is_not_execution_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - uses: example/action@pin\n"
                "        with:\n"
                "          run: python3 -m pytest tests/test_nested.py -q\n"
            ),
            "ci.yml",
        )
        assert extracted == []

    def test_non_step_yaml_scalar_is_not_execution_evidence(self) -> None:
        extracted, _ = lanes.extract_lanes_from_workflow(
            "name: ci\n"
            "env:\n"
            "  COMMAND: python3 -m pytest tests/test_env.py -q\n"
            "jobs:\n"
            "  test:\n"
            "    steps:\n"
            "      - run: python3 -m pytest tests/test_direct.py -q\n",
            "ci.yml",
        )
        assert [path for lane in extracted for path in lane.paths] == ["tests/test_direct.py"]

    def test_heredoc_body_is_not_execution_evidence(self) -> None:
        extracted, problems = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          python3 - <<'PY'\n"
                "          print('not shell execution')\n"
                "          python3 -m pytest tests/test_embedded.py -q\n"
                "          PY\n"
                "          python3 -m pytest tests/test_direct.py -q\n"
            ),
            "ci.yml",
        )
        assert problems == []
        assert [path for lane in extracted for path in lane.paths] == ["tests/test_direct.py"]

    def test_multiline_plain_run_scalar_is_not_execution_evidence(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: python3 -m pytest tests/test_one.py\n"
                "          -k selective\n"
            ),
            "ci.yml",
        )
        assert extracted == []
        assert any("multiline run scalar" in item for item in diagnostics)

    def test_folded_run_scalar_is_not_execution_evidence(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: >\n"
                "          python3 -m pytest tests/test_folded.py -q\n"
            ),
            "ci.yml",
        )
        assert extracted == []
        assert any("unsupported run block scalar" in item for item in diagnostics)

    def test_conditional_pytest_is_not_unconditional_execution_evidence(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          if [ -n $RUN_TESTS ]; then\n"
                "            python3 -m pytest tests/test_conditional.py -q\n"
                "          fi\n"
            ),
            "ci.yml",
        )
        assert extracted[0].usable is False
        assert any("control-flow pytest" in item for item in diagnostics)

    def test_function_body_pytest_is_not_unconditional_execution_evidence(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          run_tests() {\n"
                "            python3 -m pytest tests/test_function.py -q\n"
                "          }\n"
            ),
            "ci.yml",
        )
        assert extracted[0].usable is False
        assert any("control-flow pytest" in item for item in diagnostics)

    def test_control_flow_in_one_run_step_does_not_hide_another_step(self) -> None:
        extracted, _ = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          if [ -n $SETUP ]; then\n"
                "            echo setup\n"
                "          fi\n"
                "      - run: python3 -m pytest tests/test_direct.py -q\n"
            ),
            "ci.yml",
        )
        assert [path for lane in extracted for path in lane.paths] == ["tests/test_direct.py"]
        assert extracted[0].usable is True

    def test_unclosed_heredoc_in_one_run_step_does_not_hide_another_step(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          cat <<EOF\n"
                "          not closed in shell shape\n"
                "      - run: python3 -m pytest tests/test_direct.py -q\n"
            ),
            "ci.yml",
        )
        assert [path for lane in extracted for path in lane.paths] == ["tests/test_direct.py"]
        assert extracted[0].usable is True
        assert any("unclosed heredoc" in item for item in diagnostics)

    def test_workflow_pytest_addopts_selector_invalidates_lane(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            "jobs:\n"
            "  test:\n"
            "    env:\n"
            "      PYTEST_ADDOPTS: -k smoke\n"
            "    steps:\n"
            "      - run: python3 -m pytest tests/test_direct.py -q\n",
            "ci.yml",
        )
        assert extracted[0].usable is False
        assert any("workflow PYTEST_ADDOPTS" in item for item in diagnostics)

    def test_workflow_pytest_addopts_harmless_options_do_not_invalidate_lane(self) -> None:
        extracted, _ = lanes.extract_lanes_from_workflow(
            "jobs:\n"
            "  test:\n"
            "    env:\n"
            "      PYTEST_ADDOPTS: -q --tb=short\n"
            "    steps:\n"
            "      - run: python3 -m pytest tests/test_direct.py -q\n",
            "ci.yml",
        )
        assert extracted[0].usable is True

    def test_inline_pytest_addopts_invalidates_lane(self) -> None:
        extracted, diagnostics = lanes.extract_lanes_from_workflow(
            self.workflow(
                "      - run: |\n"
                "          export PYTEST_ADDOPTS=-k-smoke\n"
                "          python3 -m pytest tests/test_direct.py -q\n"
            ),
            "ci.yml",
        )
        assert extracted[0].usable is False
        assert any("PYTEST_ADDOPTS pytest invocation" in item for item in diagnostics)


class TestRepositoryGate:
    def test_registered_file_passes(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == []
        assert report["problems"] == []

    def test_unregistered_file_fails_closed(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py", "test_two.py"])
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == ["tests/test_two.py"]

    def test_non_covering_extra_lane_does_not_fail_when_coverage_is_explicit(self, tmp_path: Path) -> None:
        make_repo(
            tmp_path,
            "- run: python3 -m pytest tests/test_one.py -q\n"
            "- run: python3 -m pytest tests/test_one.py -k narrow_subset\n",
            ["test_one.py"],
        )
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == []
        assert report["problems"] == []
        assert any("selective pytest" in item for item in report["diagnostics"])

    def test_missing_workflow_fails_closed(self, tmp_path: Path) -> None:
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_one.py").write_text("def test_x():\n    pass\n")
        report = lanes.evaluate_repo(tmp_path)
        assert "no GitHub Actions workflow files found" in report["problems"]
        assert report["uncovered"] == ["tests/test_one.py"]

    def test_valid_exemption_covers_intentional_gap(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py", "test_two.py"])
        exemption = {
            "path": "tests/test_two.py",
            "reason": "manual fixture harness runs this file outside Actions",
            "owner": "mumei-demo maintainers",
            "review_date": "2999-01-01",
        }
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([exemption]))
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == []
        assert report["exempted_uncovered"] == ["tests/test_two.py"]
        assert report["problems"] == []

    def test_whitespace_only_exemption_metadata_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py", "test_two.py"])
        exemption = {
            "path": "tests/test_two.py",
            "reason": "   ",
            "owner": "owner",
            "review_date": "2999-01-01",
        }
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([exemption]))
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == ["tests/test_two.py"]
        assert any("non-empty strings" in problem for problem in report["problems"])

    def test_exemption_without_required_metadata_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py", "test_two.py"])
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([{"path": "tests/test_two.py"}]))
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == ["tests/test_two.py"]
        assert any("exact fields" in problem for problem in report["problems"])

    def test_expired_exemption_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py", "test_two.py"])
        exemption = {
            "path": "tests/test_two.py",
            "reason": "obsolete",
            "owner": "owner",
            "review_date": "2000-01-01",
        }
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([exemption]))
        report = lanes.evaluate_repo(tmp_path)
        assert report["uncovered"] == ["tests/test_two.py"]
        assert any("expired" in problem for problem in report["problems"])

    def test_stale_exemption_for_covered_file_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py tests/test_two.py -q\n", ["test_one.py", "test_two.py"])
        exemption = {
            "path": "tests/test_two.py",
            "reason": "obsolete",
            "owner": "owner",
            "review_date": "2999-01-01",
        }
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([exemption]))
        report = lanes.evaluate_repo(tmp_path)
        assert any("stale" in problem for problem in report["problems"])

    def test_exemption_for_missing_file_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        exemption = {
            "path": "tests/test_missing.py",
            "reason": "typo",
            "owner": "owner",
            "review_date": "2999-01-01",
        }
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text(json.dumps([exemption]))
        report = lanes.evaluate_repo(tmp_path)
        assert any("does not exist" in problem for problem in report["problems"])

    def test_malformed_exemption_json_is_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        (tmp_path / "tests" / lanes.EXEMPTIONS_NAME).write_text("not json")
        assert any("not parseable" in problem for problem in lanes.evaluate_repo(tmp_path)["problems"])

    def test_selective_pytest_config_addopts_are_rejected(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -k smoke\n", encoding="utf-8")
        report = lanes.evaluate_repo(tmp_path)
        assert any("configuration addopts" in problem for problem in report["problems"])

    def test_harmless_pytest_config_addopts_are_accepted(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -q --tb=short\n", encoding="utf-8")
        report = lanes.evaluate_repo(tmp_path)
        assert report["problems"] == []
        assert report["uncovered"] == []

    def test_pyproject_pytest_addopts_are_checked(self, tmp_path: Path) -> None:
        make_repo(tmp_path, "- run: python3 -m pytest tests/test_one.py -q\n", ["test_one.py"])
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\naddopts = ['-q', '--tb=short']\n", encoding="utf-8"
        )
        assert lanes.evaluate_repo(tmp_path)["problems"] == []
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\naddopts = ['-q', '--lf']\n", encoding="utf-8"
        )
        assert any("configuration addopts" in problem for problem in lanes.evaluate_repo(tmp_path)["problems"])

    def test_current_repository_has_no_uncovered_tests_or_exemption_problems(self) -> None:
        root = Path(__file__).resolve().parent.parent
        report = lanes.evaluate_repo(root)
        assert report["uncovered"] == []
        assert report["problems"] == []
        assert report["usable_lanes"] > 0
