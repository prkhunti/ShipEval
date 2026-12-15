# CI gates

Install from a reviewed checkout until a registry release exists. The bundled
composite Action requires `shipeval` to be installed and checked out beside it.
It is not a published `shipeval-action@v1` repository.

## GitHub Actions

```yaml
name: Application evaluation
on: [push, pull_request]
permissions:
  contents: read
jobs:
  evaluate:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: python -m pip install .
      - uses: ./.github/actions/run
        with:
          config: examples/quickstart/shipeval.yaml
```

This example runs within the ShipEval checkout. For another repository, install
ShipEval from a reviewed local checkout or wheel and run `shipeval run` directly
against that application's config. Do not invent a registry package or Action tag.

## GitLab CI

```yaml
evaluate:
  image: python:3.12-slim
  timeout: 10m
  script:
    - python -m pip install .
    - shipeval run examples/quickstart/shipeval.yaml --format json > shipeval-report.json
  artifacts:
    when: always
    paths: [shipeval-report.json]
```

Both examples preserve nonzero CLI exit status. Never grant secrets to untrusted
pull-request targets; tests execute Python. Report artifacts still include test
names and configured thresholds, so use appropriate artifact access controls.
