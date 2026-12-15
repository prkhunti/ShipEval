"""Create and run local evaluation projects without services."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from importlib.resources import files
from pathlib import Path

from .config import RunConfig, load_config
from .runner import RunReport, run


def _initialize(directory: Path) -> None:
    names = ("shipeval.yaml", "shipeval_target.py")
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / name).exists() for name in names):
        raise FileExistsError("Starter files already exist")
    created = []
    try:
        for name in names:
            content = (
                files("shipeval").joinpath("templates", name + ".txt").read_text(encoding="utf-8")
            )
            path = directory / name
            with path.open("x", encoding="utf-8") as stream:
                created.append(path)
                stream.write(content)
    except Exception:
        for path in created:
            path.unlink()
        raise


def _demo(regression: bool) -> RunReport:
    """Exercise the real gate with local, synthetic order responses."""
    config = RunConfig.model_validate(
        {
            "target": "demo.py:respond",
            "tests": [
                {
                    "name": "store_hours",
                    "input": "When do you open?",
                    "expect": {"contains": ["09:00"]},
                },
                {
                    "name": "order_lookup",
                    "input": "Where is my order?",
                    "critical": True,
                    "expect": {"tool": "lookup_order"},
                },
            ],
            "release": {"min_pass_rate": 0.5, "critical_cases": 1.0},
        }
    )

    def respond(prompt: str) -> str | dict:
        if prompt == "When do you open?":
            return "We open at 09:00."
        return {"text": "Shipped", "tools": [] if regression else ["lookup_order"]}

    return asyncio.run(run(config, respond))


def _execute(path: Path) -> RunReport:
    config = load_config(path)
    filename, _, function = config.target.rpartition(":")
    target_path = (path.parent / filename).resolve()
    spec = importlib.util.spec_from_file_location("_shipeval_target", target_path)
    if spec is None or spec.loader is None:
        raise ValueError("Target cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    previous_path = sys.path.copy()
    previous_module = sys.modules.get(spec.name)
    try:
        sys.path.insert(0, str(target_path.parent))
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        target = getattr(module, function)
        if not callable(target):
            raise ValueError("Target is not callable")
        return asyncio.run(run(config, target))
    finally:
        sys.path[:] = previous_path
        if previous_module is None:
            sys.modules.pop(spec.name, None)
        else:
            sys.modules[spec.name] = previous_module


def _summary(report: RunReport) -> str:
    counts = {
        state: sum(case.status == state for case in report.cases)
        for state in ("pass", "fail", "error")
    }
    critical = sum(case.critical and case.status != "pass" for case in report.cases)
    lines = [
        f"{counts['pass']} passed, {counts['fail']} failed, {counts['error']} errors",
        f"{critical} critical failures",
        "",
        f"SHIP: {'APPROVED' if report.approved else 'BLOCKED'}",
    ]
    for case in report.cases:
        if case.status != "pass":
            # JSON escaping prevents case names from introducing terminal controls.
            lines.append(f"- {json.dumps(case.name)}: {', '.join(case.failed_checks)}")
    lines.extend(f"- {reason}" for reason in report.blocking_reasons)
    lines.append("Configured checks only; not a guarantee of safety or quality.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Execute init or run with CI-friendly statuses.

    Parameters
    ----------
    argv : list[str] or None
        Arguments, or the current process arguments when omitted.

    Returns
    -------
    int
        0 for approval/success, 1 for blocked evaluations, 2 for setup errors.
    """
    parser = argparse.ArgumentParser(description="ShipEval: test before you ship")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run a synthetic release gate without files")
    demo.add_argument("--regression", action="store_true", help="Omit a required tool call")
    demo.add_argument("--format", choices=("text", "json"), default="text")
    init = commands.add_parser("init", help="Create a synthetic local starter")
    init.add_argument("directory", nargs="?", type=Path, default=Path("."))
    check = commands.add_parser("run", help="Run a trusted local Python target")
    check.add_argument("config", nargs="?", type=Path, default=Path("shipeval.yaml"))
    check.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    if args.command == "init":
        try:
            _initialize(args.directory)
        except FileExistsError:
            print("shipeval: starter files exist; nothing overwritten", file=sys.stderr)
            return 2
        except OSError:
            print("shipeval: cannot create starter files", file=sys.stderr)
            return 2
        print("Created shipeval.yaml and shipeval_target.py. Run shipeval run in that directory.")
        return 0
    try:
        # Keep target print/log output out of reports, including invalid-target errors.
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            report = (
                _demo(args.regression)
                if args.command == "demo"
                else _execute(args.config.resolve())
            )
    except (Exception, SystemExit):
        print(
            "shipeval: invalid configuration or target could not be loaded; "
            "check the YAML and Python target",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report.to_dict(), indent=2) if args.format == "json" else _summary(report))
    return 0 if report.approved else 1
