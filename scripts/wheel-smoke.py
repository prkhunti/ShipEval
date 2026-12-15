"""Run the documented offline workflow outside the repository."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> None:
    """Check both gate decisions, starter resources and failure exit codes."""
    executable = Path(sys.executable).with_name("shipeval.exe" if os.name == "nt" else "shipeval")
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    with TemporaryDirectory() as project:

        def invoke(*args: str, expected: int = 0) -> str:
            result = subprocess.run(
                [str(executable), *args],
                cwd=project,
                env=env,
                capture_output=True,
                encoding="utf-8",
                timeout=30,
            )
            assert result.returncode == expected, (args, result.stdout, result.stderr)
            return result.stdout

        assert "SHIP: APPROVED" in invoke("demo")
        assert "SHIP: BLOCKED" in invoke("demo", "--regression", expected=1)
        invoke("init")
        invoke("init", expected=2)
        report = json.loads(invoke("run", "--format", "json"))
        assert report["approved"] and len(report["cases"]) == 2
        invoke("run", "missing.yaml", expected=2)
    print("Wheel verified: approval, blocked release, starter, JSON report and setup errors.")


if __name__ == "__main__":
    main()
