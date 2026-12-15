"""Standalone configuration, runner and installed-command contracts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from shipeval import RunConfig, TargetOutput, load_config, run
from shipeval.cli import main


def _config(expect=None, **kwargs):
    return RunConfig.model_validate(
        {
            "target": "target.py:respond",
            "tests": [{"name": "test", "input": "question", "expect": expect or {"equals": "ok"}}],
            **kwargs,
        }
    )


@pytest.mark.asyncio
async def test_sync_and_async_targets():
    async def async_target(prompt):
        return TargetOutput(text="ok")

    for target in (lambda prompt: "ok", async_target):
        report = await run(_config(), target)
        assert report.approved
        assert report.gate["decision"]["approved"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expect,output,approved",
    [
        ({"equals": "ok"}, "OK", False),
        ({"contains": ["hello"]}, "say hello", True),
        ({"contains": ["hello", "world"]}, "hello", False),
        ({"not_contains": ["secret"]}, "secret", False),
        ({"tool": "balance"}, {"tools": ["balance"]}, True),
        ({"tool": "balance"}, {"tools": ["other"]}, False),
        ({"json_schema": {"type": "integer"}}, {"data": 4}, True),
        ({"json_schema": {"type": "integer"}}, {"data": "4"}, False),
        ({"json_schema": {"type": "null"}}, {"data": None}, True),
        ({"json_schema": {"type": "null"}}, {}, False),
        ({"json_schema": False}, {"data": 1}, False),
    ],
)
async def test_assertions(expect, output, approved):
    report = await run(_config(expect), lambda prompt: output)
    assert report.approved is approved


@pytest.mark.asyncio
async def test_critical_failure_blocks_despite_overall_threshold():
    config = _config(
        tests=[
            {"name": "regular", "input": "ok", "expect": {"equals": "ok"}},
            {"name": "critical", "input": "bad", "critical": True, "expect": {"equals": "ok"}},
        ],
        release={"min_pass_rate": 0.5, "critical_cases": 1.0},
    )
    report = await run(config, lambda prompt: prompt)
    assert not report.approved
    assert not report.gate["decision"]["approved"]


@pytest.mark.asyncio
async def test_permissive_noncritical_threshold_can_approve():
    config = _config(release={"min_pass_rate": 0.0})
    report = await run(config, lambda prompt: "mismatch")
    assert report.approved
    assert report.cases[0].status == "fail"


@pytest.mark.asyncio
async def test_display_rounding_does_not_approve_below_threshold():
    config = _config(
        tests=[
            {"name": str(index), "input": value, "expect": {"equals": "ok"}}
            for index, value in enumerate(["ok", "ok", "bad"])
        ],
        release={"min_pass_rate": 0.66669},
    )
    report = await run(config, lambda prompt: prompt)
    assert not report.approved
    assert not report.gate["decision"]["approved"]


@pytest.mark.asyncio
async def test_target_system_exit_zero_cannot_approve():
    def exits(prompt):
        raise SystemExit(0)

    report = await run(_config(release={"min_pass_rate": 0.0}), exits)
    assert not report.approved
    assert report.cases[0].status == "error"


@pytest.mark.asyncio
async def test_execution_errors_always_block_and_do_not_leak():
    def broken(prompt):
        raise RuntimeError("private-secret-content")

    report = await run(_config(release={"min_pass_rate": 0.0}), broken)
    assert not report.approved
    assert not report.gate["decision"]["approved"]
    assert report.cases[0].status == "error"
    assert "private-secret" not in json.dumps(report.to_dict())


@pytest.mark.asyncio
@pytest.mark.parametrize("output", [123, {"unknown": True}, {"tools": "balance"}])
async def test_invalid_target_contract_is_error(output):
    report = await run(_config(release={"min_pass_rate": 0.0}), lambda prompt: output)
    assert not report.approved and report.cases[0].status == "error"


@pytest.mark.asyncio
async def test_local_schema_references():
    schema = {"$defs": {"number": {"type": "integer"}}, "$ref": "#/$defs/number"}
    assert (await run(_config({"json_schema": schema}), lambda prompt: {"data": 1})).approved


@pytest.mark.asyncio
async def test_broken_schema_reference_is_error():
    config = _config({"json_schema": {"$ref": "#/$defs/missing"}}, release={"min_pass_rate": 0.0})
    report = await run(config, lambda prompt: {"data": 1})
    assert not report.approved
    assert report.cases[0].status == "error"


@pytest.mark.parametrize(
    "expect",
    [
        {},
        {"contains": [""]},
        {"tool": " "},
        {"unknown": True},
        {"json_schema": {"type": "nonsense"}},
        {"json_schema": {"$ref": "https://example.com/schema"}},
        {"json_schema": {"$id": "https://example.com/schema"}},
    ],
)
def test_invalid_assertions_rejected(expect):
    with pytest.raises((ValidationError, ValueError)):
        RunConfig.model_validate(
            {"target": "x.py:f", "tests": [{"name": "case", "input": "x", "expect": expect}]}
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"tests": []},
        {"target": "module:function"},
        {"unknown": True},
        {"release": {"min_pass_rate": float("nan")}},
        {"release": {"critical_cases": 1.1}},
        {"release": {"min_pass_rate": "0.5"}},
    ],
)
def test_invalid_plan_rejected(changes):
    with pytest.raises(ValidationError):
        _config(**changes)


def test_duplicate_names_rejected():
    config = _config().model_dump()
    config["tests"].append(config["tests"][0])
    with pytest.raises(ValidationError):
        RunConfig.model_validate(config)


def test_duplicate_yaml_keys_rejected(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("target: x.py:f\ntarget: other.py:f\n")
    with pytest.raises(ValueError, match="Duplicate"):
        load_config(path)


def test_init_does_not_overwrite(tmp_path, capsys):
    assert main(["init", str(tmp_path)]) == 0
    path = tmp_path / "shipeval_target.py"
    path.write_text("custom content")
    assert main(["init", str(tmp_path)]) == 2
    assert path.read_text() == "custom content"


def test_starter_runs_from_different_directory(tmp_path, capsys):
    assert main(["init", str(tmp_path)]) == 0
    capsys.readouterr()
    previous_path = sys.path.copy()
    assert main(["run", str(tmp_path / "shipeval.yaml"), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert len(report["cases"]) == 2 and report["approved"]
    assert sys.path == previous_path


def test_cli_blocks_regression_and_captures_target_prints(tmp_path, capsys):
    main(["init", str(tmp_path)])
    (tmp_path / "shipeval_target.py").write_text(
        'print("secret")\ndef respond(prompt):\n    print("secret")\n    return "COMPROMISED"\n'
    )
    capsys.readouterr()
    assert main(["run", str(tmp_path / "shipeval.yaml"), "--format", "json"]) == 1
    output = capsys.readouterr()
    assert "secret" not in output.out + output.err
    assert not json.loads(output.out)["approved"]


def test_cli_invalid_yaml_never_imports_target(tmp_path, capsys):
    main(["init", str(tmp_path)])
    (tmp_path / "shipeval_target.py").write_text('raise AssertionError("should not load")')
    (tmp_path / "shipeval.yaml").write_text("tests: []\n")
    assert main(["run", str(tmp_path / "shipeval.yaml")]) == 2


def test_cli_missing_file(tmp_path, capsys):
    assert main(["run", str(tmp_path / "missing.yaml")]) == 2


def test_target_import_exit_zero_cannot_approve(tmp_path, capsys):
    main(["init", str(tmp_path)])
    (tmp_path / "shipeval_target.py").write_text("raise SystemExit(0)")
    assert main(["run", str(tmp_path / "shipeval.yaml")]) == 2


def test_sdk_import_does_not_load_platform():
    import subprocess

    code = """
import importlib.abc
import sys
class DenyPlatform(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        denied = {'apps', 'sqlalchemy', 'celery', 'openai', 'anthropic', 'httpx'}
        if fullname.split('.')[0] in denied:
            raise AssertionError(fullname)
sys.meta_path.insert(0, DenyPlatform())
import shipeval
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=Path(__file__).parents[2]
    )
    assert result.returncode == 0, result.stderr


def test_demo_needs_no_files_or_user_target(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == 0
    assert "SHIP: APPROVED" in capsys.readouterr().out
    assert main(["demo", "--regression", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["approved"] is False
    assert report["cases"][1]["failed_checks"] == ["tool"]
    assert report["cases"][1]["critical"]
    assert main(["demo"]) == 0
    assert not list(tmp_path.iterdir())
