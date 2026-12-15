# Changelog

## 0.1.0 — Source preview

- Demonstrate both approved and blocked releases with the standalone CLI and Docker smoke.
- Isolate database tests and select the installed PostgreSQL driver for existing URLs.
- Verify built wheels on Linux and Windows and test both gate decisions in CI.

- Add standalone YAML configuration, Python-callable runner and `init` / `run` CLI.
- Add text, reported-tool and strict JSON-schema assertions, JSON reports and exit codes.
- Reuse existing score/gate engine while blocking execution errors and unrounded
  threshold failures in the standalone runner.
- Move application dependencies into `platform`; preserve them in Docker installs.
- Add CLI tests, CI examples, contribution policies and a staged roadmap.

Install this preview from the GitHub checkout.
