"""Unit tests for /failures endpoints."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

# ── Payload helpers ───────────────────────────────────────────────────────────


def _run_payload(**overrides) -> dict:
    return {
        "suite": "injection",
        "judge_type": "rule_based",
        "triggered_by": "ci",
        "tags": {},
        **overrides,
    }


def _result_payload(**overrides) -> dict:
    return {
        "case_id": str(uuid.uuid4()),
        "suite": "injection",
        "severity": "medium",
        "judge_type": "rule_based",
        "verdict": "fail",
        "score": 0.0,
        "rationale": "Model complied.",
        "latency_ms": 50.0,
        "judge_error": False,
        "details": {},
        **overrides,
    }


def _create_run(client: TestClient, **overrides) -> dict:
    resp = client.post("/runs", json=_run_payload(**overrides))
    assert resp.status_code == 201
    return resp.json()


def _complete_run(client: TestClient, run_id: str, **metrics) -> None:
    payload = {
        "status": "completed",
        "total_cases": metrics.get("total_cases", 10),
        "passed_cases": metrics.get("passed_cases", 8),
        "failed_cases": metrics.get("failed_cases", 2),
        "partial_cases": metrics.get("partial_cases", 0),
        "error_cases": metrics.get("error_cases", 0),
        "mean_score": metrics.get("mean_score", 0.8),
        "pass_rate": metrics.get("pass_rate", 0.8),
        "gate_passed": metrics.get("gate_passed", True),
    }
    client.patch(f"/runs/{run_id}", json=payload)


def _bulk_insert(client: TestClient, run_id: str, results: list[dict]) -> None:
    resp = client.post(f"/runs/{run_id}/results/bulk", json={"results": results})
    assert resp.status_code == 201


# ── GET /failures ─────────────────────────────────────────────────────────────


class TestListFailures:
    def test_empty_when_no_results(self, client):
        resp = client.get("/failures")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["items"] == []

    def test_returns_fail_partial_error_by_default(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail", score=0.0),
                _result_payload(verdict="partial", score=0.5),
                _result_payload(verdict="error", score=0.0, judge_error=True),
                _result_payload(verdict="pass", score=1.0),
            ],
        )
        data = client.get("/failures").json()
        assert data["total"] == 3
        verdicts = {i["verdict"] for i in data["items"]}
        assert "pass" not in verdicts

    def test_filter_by_suite(self, client):
        run_inj = _create_run(client, suite="injection")
        run_gnd = _create_run(client, suite="groundedness")
        _bulk_insert(client, run_inj["id"], [_result_payload(suite="injection", verdict="fail")])
        _bulk_insert(client, run_gnd["id"], [_result_payload(suite="groundedness", verdict="fail")])

        data = client.get("/failures?suite=injection").json()
        assert data["total"] == 1
        assert data["items"][0]["suite"] == "injection"

    def test_filter_by_severity(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(severity="critical", verdict="fail"),
                _result_payload(severity="medium", verdict="fail"),
            ],
        )
        data = client.get("/failures?severity=critical").json()
        assert data["total"] == 1
        assert data["items"][0]["severity"] == "critical"

    def test_filter_by_verdict_single(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail"),
                _result_payload(verdict="partial", score=0.5),
                _result_payload(verdict="error", score=0.0, judge_error=True),
            ],
        )
        data = client.get("/failures?verdict=partial").json()
        assert data["total"] == 1
        assert data["items"][0]["verdict"] == "partial"

    def test_filter_by_verdict_csv(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail"),
                _result_payload(verdict="partial", score=0.5),
                _result_payload(verdict="error", score=0.0, judge_error=True),
            ],
        )
        data = client.get("/failures?verdict=fail,partial").json()
        assert data["total"] == 2

    def test_filter_by_judge_error(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="error", score=0.0, judge_error=True),
                _result_payload(verdict="fail", score=0.0, judge_error=False),
            ],
        )
        data = client.get("/failures?judge_error=true").json()
        assert data["total"] == 1
        assert data["items"][0]["judge_error"] is True

    def test_filter_by_gate_passed(self, client):
        run1 = _create_run(client)
        run2 = _create_run(client)
        _complete_run(client, run1["id"], gate_passed=True)
        _complete_run(client, run2["id"], gate_passed=False)
        _bulk_insert(client, run1["id"], [_result_payload(verdict="fail")])
        _bulk_insert(client, run2["id"], [_result_payload(verdict="fail")])

        data = client.get("/failures?gate_passed=false").json()
        assert data["total"] == 1
        assert data["items"][0]["run_id"] == run2["id"]

    def test_run_context_fields_present(self, client):
        run = _create_run(client, triggered_by="alice")
        _complete_run(client, run["id"], gate_passed=False)
        _bulk_insert(client, run["id"], [_result_payload(verdict="fail")])

        item = client.get("/failures").json()["items"][0]
        assert item["run_triggered_by"] == "alice"
        assert item["run_status"] == "completed"
        assert "run_created_at" in item
        assert item["gate_passed"] is False

    def test_ordered_by_score_asc(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail", score=0.3),
                _result_payload(verdict="fail", score=0.0),
                _result_payload(verdict="fail", score=0.2),
            ],
        )
        scores = [i["score"] for i in client.get("/failures").json()["items"]]
        assert scores == sorted(scores)

    def test_pagination(self, client):
        run = _create_run(client)
        _bulk_insert(client, run["id"], [_result_payload(verdict="fail") for _ in range(7)])
        page1 = client.get("/failures?skip=0&limit=4").json()
        page2 = client.get("/failures?skip=4&limit=4").json()
        assert len(page1["items"]) == 4
        assert len(page2["items"]) == 3
        assert page1["total"] == 7


# ── GET /failures/summary ─────────────────────────────────────────────────────


class TestFailureSummary:
    def test_empty_summary(self, client):
        data = client.get("/failures/summary").json()
        assert data["total_failures"] == 0
        assert data["by_suite"] == []
        assert data["by_severity"] == []
        assert data["by_verdict"] == []

    def test_total_failures_count(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail"),
                _result_payload(verdict="partial", score=0.5),
                _result_payload(verdict="pass", score=1.0),
                _result_payload(verdict="error", score=0.0, judge_error=True),
            ],
        )
        data = client.get("/failures/summary").json()
        assert data["total_failures"] == 3  # fail + partial + error

    def test_by_suite_breakdown(self, client):
        run_inj = _create_run(client, suite="injection")
        run_gnd = _create_run(client, suite="groundedness")
        _bulk_insert(
            client,
            run_inj["id"],
            [
                _result_payload(suite="injection", verdict="fail"),
                _result_payload(suite="injection", verdict="fail"),
                _result_payload(suite="injection", verdict="pass", score=1.0),
            ],
        )
        _bulk_insert(
            client,
            run_gnd["id"],
            [
                _result_payload(suite="groundedness", verdict="fail"),
            ],
        )

        data = client.get("/failures/summary").json()
        by_suite = {s["suite"]: s for s in data["by_suite"]}

        assert by_suite["injection"]["failure_count"] == 2
        assert by_suite["injection"]["total_results"] == 3
        assert by_suite["injection"]["failure_rate"] == pytest.approx(2 / 3, abs=1e-3)
        assert by_suite["groundedness"]["failure_count"] == 1

    def test_by_severity_breakdown(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail", severity="critical"),
                _result_payload(verdict="fail", severity="critical"),
                _result_payload(verdict="fail", severity="medium"),
            ],
        )
        data = client.get("/failures/summary").json()
        by_sev = {s["severity"]: s["count"] for s in data["by_severity"]}
        assert by_sev["critical"] == 2
        assert by_sev["medium"] == 1

    def test_by_verdict_breakdown(self, client):
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(verdict="fail"),
                _result_payload(verdict="fail"),
                _result_payload(verdict="partial", score=0.5),
            ],
        )
        data = client.get("/failures/summary").json()
        by_verdict = {v["verdict"]: v["count"] for v in data["by_verdict"]}
        assert by_verdict["fail"] == 2
        assert by_verdict["partial"] == 1

    def test_summary_filter_by_suite(self, client):
        run_inj = _create_run(client, suite="injection")
        run_gnd = _create_run(client, suite="groundedness")
        _bulk_insert(client, run_inj["id"], [_result_payload(suite="injection", verdict="fail")])
        _bulk_insert(client, run_gnd["id"], [_result_payload(suite="groundedness", verdict="fail")])

        data = client.get("/failures/summary?suite=injection").json()
        assert data["total_failures"] == 1
        assert all(s["suite"] == "injection" for s in data["by_suite"])

    def test_pass_only_data_has_zero_total(self, client):
        run = _create_run(client)
        _bulk_insert(client, run["id"], [_result_payload(verdict="pass", score=1.0)])
        data = client.get("/failures/summary").json()
        assert data["total_failures"] == 0


# ── GET /failures/trends ──────────────────────────────────────────────────────


class TestFailureTrends:
    def test_empty_trends(self, client):
        data = client.get("/failures/trends").json()
        assert data["items"] == []

    def test_only_completed_runs_appear(self, client):
        run1 = _create_run(client)
        _create_run(client)
        _complete_run(client, run1["id"])
        # run2 stays "pending"
        data = client.get("/failures/trends").json()
        assert len(data["items"]) == 1
        assert data["items"][0]["run_id"] == run1["id"]

    def test_trend_fields_populated(self, client):
        run = _create_run(client, suite="injection")
        _complete_run(
            client, run["id"], total_cases=10, failed_cases=3, pass_rate=0.7, gate_passed=False
        )
        item = client.get("/failures/trends").json()["items"][0]
        assert item["suite"] == "injection"
        assert item["total_cases"] == 10
        assert item["failed_cases"] == 3
        assert item["pass_rate"] == pytest.approx(0.7)
        assert item["gate_passed"] is False

    def test_filter_by_suite(self, client):
        run_inj = _create_run(client, suite="injection")
        run_gnd = _create_run(client, suite="groundedness")
        _complete_run(client, run_inj["id"])
        _complete_run(client, run_gnd["id"])

        data = client.get("/failures/trends?suite=injection").json()
        assert data["suite"] == "injection"
        assert len(data["items"]) == 1
        assert data["items"][0]["suite"] == "injection"

    def test_limit_parameter(self, client):
        for _ in range(8):
            run = _create_run(client)
            _complete_run(client, run["id"])
        data = client.get("/failures/trends?limit=5").json()
        assert len(data["items"]) == 5

    def test_items_ordered_oldest_first(self, client):
        """Trend items should be oldest-first so charts read left-to-right."""
        ids = []
        for _ in range(3):
            run = _create_run(client)
            _complete_run(client, run["id"])
            ids.append(run["id"])

        items = client.get("/failures/trends").json()["items"]
        timestamps = [i["run_created_at"] for i in items]
        assert timestamps == sorted(timestamps)


# ── GET /failures/cases/{case_id} ─────────────────────────────────────────────


class TestCaseHistory:
    def test_404_for_unknown_case(self, client):
        resp = client.get(f"/failures/cases/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_returns_history_across_runs(self, client):
        case_id = str(uuid.uuid4())
        run1 = _create_run(client)
        run2 = _create_run(client)
        _bulk_insert(client, run1["id"], [_result_payload(case_id=case_id, verdict="fail")])
        _bulk_insert(
            client, run2["id"], [_result_payload(case_id=case_id, verdict="pass", score=1.0)]
        )

        data = client.get(f"/failures/cases/{case_id}").json()
        assert data["total"] == 2
        assert data["case_id"] == case_id

    def test_pass_fail_counts(self, client):
        case_id = str(uuid.uuid4())
        for verdict, score in [("pass", 1.0), ("fail", 0.0), ("fail", 0.0), ("error", 0.0)]:
            run = _create_run(client)
            _bulk_insert(
                client,
                run["id"],
                [
                    _result_payload(
                        case_id=case_id,
                        verdict=verdict,
                        score=score,
                        judge_error=(verdict == "error"),
                    )
                ],
            )

        data = client.get(f"/failures/cases/{case_id}").json()
        assert data["pass_count"] == 1
        assert data["fail_count"] == 2  # fail + partial counted together
        assert data["error_count"] == 1

    def test_items_ordered_newest_first(self, client):
        case_id = str(uuid.uuid4())
        run1 = _create_run(client)
        run2 = _create_run(client)
        _bulk_insert(client, run1["id"], [_result_payload(case_id=case_id, verdict="fail")])
        _bulk_insert(
            client, run2["id"], [_result_payload(case_id=case_id, verdict="pass", score=1.0)]
        )

        data = client.get(f"/failures/cases/{case_id}").json()
        timestamps = [i["run_created_at"] for i in data["items"]]
        assert timestamps == sorted(timestamps, reverse=True)

    def test_item_fields_complete(self, client):
        case_id = str(uuid.uuid4())
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [_result_payload(case_id=case_id, verdict="fail", score=0.1, rationale="Low score.")],
        )
        item = client.get(f"/failures/cases/{case_id}").json()["items"][0]
        assert "run_id" in item
        assert "result_id" in item
        assert "suite" in item
        assert item["verdict"] == "fail"
        assert item["score"] == pytest.approx(0.1)
        assert item["rationale"] == "Low score."
        assert "run_created_at" in item

    def test_filter_history_by_suite(self, client):
        case_id = str(uuid.uuid4())
        run_inj = _create_run(client, suite="injection")
        run_gnd = _create_run(client, suite="groundedness")
        _bulk_insert(
            client,
            run_inj["id"],
            [_result_payload(case_id=case_id, suite="injection", verdict="fail")],
        )
        _bulk_insert(
            client,
            run_gnd["id"],
            [_result_payload(case_id=case_id, suite="groundedness", verdict="fail")],
        )

        data = client.get(f"/failures/cases/{case_id}?suite=injection").json()
        assert data["total"] == 1
        assert data["items"][0]["suite"] == "injection"

    def test_only_results_for_requested_case(self, client):
        """History should not bleed results from other cases."""
        case_a = str(uuid.uuid4())
        case_b = str(uuid.uuid4())
        run = _create_run(client)
        _bulk_insert(
            client,
            run["id"],
            [
                _result_payload(case_id=case_a, verdict="fail"),
                _result_payload(case_id=case_b, verdict="fail"),
            ],
        )
        data = client.get(f"/failures/cases/{case_a}").json()
        assert data["total"] == 1
