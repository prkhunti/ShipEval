"""Unit tests for /runs endpoints."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

# ── Payloads ──────────────────────────────────────────────────────────────────


def _run_payload(**overrides) -> dict:
    return {
        "suite": "groundedness",
        "judge_type": "hybrid",
        "triggered_by": "ci",
        "tags": {"env": "test"},
        **overrides,
    }


def _result_payload(**overrides) -> dict:
    return {
        "case_id": str(uuid.uuid4()),
        "suite": "groundedness",
        "severity": "medium",
        "judge_type": "hybrid",
        "verdict": "pass",
        "score": 0.9,
        "rationale": "All checks passed.",
        "latency_ms": 150.0,
        "judge_error": False,
        "details": {"checks": {"citation_present": True}},
        **overrides,
    }


def _create_run(client: TestClient, **overrides) -> dict:
    resp = client.post("/runs", json=_run_payload(**overrides))
    assert resp.status_code == 201
    return resp.json()


# ── POST /runs ─────────────────────────────────────────────────────────────────


class TestCreateRun:
    def test_creates_pending_run(self, client):
        data = _create_run(client)
        assert data["status"] == "pending"
        assert data["suite"] == "groundedness"
        assert data["judge_type"] == "hybrid"
        assert data["gate_passed"] is None
        assert data["total_cases"] is None
        assert uuid.UUID(data["id"])

    def test_optional_fields_are_null(self, client):
        data = _create_run(client)
        assert data["system_id"] is None
        assert data["system_version_id"] is None
        assert data["dataset_id"] is None
        assert data["started_at"] is None
        assert data["completed_at"] is None

    def test_with_system_and_dataset_ids(self, client):
        system = client.post(
            "/systems",
            json={"name": "run-target", "type": "model"},
        ).json()
        dataset = client.post(
            "/datasets",
            json={"name": "run-dataset", "suite": "groundedness"},
        ).json()
        sys_id = system["id"]
        ds_id = dataset["id"]
        data = _create_run(client, system_id=sys_id, dataset_id=ds_id)
        assert data["system_id"] == sys_id
        assert data["dataset_id"] == ds_id

    def test_all_suites_accepted(self, client):
        for suite in (
            "groundedness",
            "injection",
            "refusal",
            "schema_output",
            "bias",
            "regression",
        ):
            data = _create_run(client, suite=suite)
            assert data["suite"] == suite

    def test_triggered_by_stored(self, client):
        data = _create_run(client, triggered_by="alice")
        assert data["triggered_by"] == "alice"


# ── GET /runs ──────────────────────────────────────────────────────────────────


class TestListRuns:
    def test_empty_list(self, client):
        resp = client.get("/runs")
        assert resp.status_code == 200
        assert resp.json() == {"total": 0, "items": []}

    def test_lists_created_runs(self, client):
        _create_run(client, suite="groundedness")
        _create_run(client, suite="injection")
        resp = client.get("/runs")
        data = resp.json()
        assert data["total"] == 2

    def test_filter_by_suite(self, client):
        _create_run(client, suite="groundedness")
        _create_run(client, suite="injection")
        resp = client.get("/runs?suite=groundedness")
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["suite"] == "groundedness"

    def test_filter_by_status(self, client):
        run = _create_run(client)
        # Update one to completed
        client.patch(f"/runs/{run['id']}", json={"status": "completed"})
        resp = client.get("/runs?status=completed")
        assert resp.json()["total"] == 1
        resp2 = client.get("/runs?status=pending")
        assert resp2.json()["total"] == 0

    def test_filter_by_gate_passed(self, client):
        run1 = _create_run(client)
        run2 = _create_run(client)
        client.patch(f"/runs/{run1['id']}", json={"gate_passed": True, "status": "completed"})
        client.patch(f"/runs/{run2['id']}", json={"gate_passed": False, "status": "completed"})
        resp = client.get("/runs?gate_passed=true")
        assert resp.json()["total"] == 1

    def test_pagination(self, client):
        for _ in range(5):
            _create_run(client)
        resp = client.get("/runs?skip=0&limit=3")
        assert len(resp.json()["items"]) == 3
        resp2 = client.get("/runs?skip=3&limit=3")
        assert len(resp2.json()["items"]) == 2

    def test_ordered_newest_first(self, client):
        r1 = _create_run(client, suite="groundedness")
        r2 = _create_run(client, suite="injection")
        items = client.get("/runs").json()["items"]
        # Most recent first
        assert items[0]["id"] == r2["id"]
        assert items[1]["id"] == r1["id"]


# ── GET /runs/{id} ────────────────────────────────────────────────────────────


class TestGetRun:
    def test_returns_run(self, client):
        run = _create_run(client)
        resp = client.get(f"/runs/{run['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == run["id"]

    def test_404_on_missing(self, client):
        resp = client.get(f"/runs/{uuid.uuid4()}")
        assert resp.status_code == 404


# ── PATCH /runs/{id} ──────────────────────────────────────────────────────────


class TestUpdateRun:
    def test_update_status_to_running(self, client):
        run = _create_run(client)
        resp = client.patch(f"/runs/{run['id']}", json={"status": "running"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "running"

    def test_update_with_aggregate_metrics(self, client):
        run = _create_run(client)
        payload = {
            "status": "completed",
            "gate_passed": True,
            "total_cases": 10,
            "passed_cases": 9,
            "failed_cases": 1,
            "partial_cases": 0,
            "error_cases": 0,
            "mean_score": 0.92,
            "pass_rate": 0.9,
            "critical_pass_rate": 1.0,
            "mean_latency_ms": 210.5,
        }
        resp = client.patch(f"/runs/{run['id']}", json=payload)
        data = resp.json()
        assert data["gate_passed"] is True
        assert data["total_cases"] == 10
        assert data["mean_score"] == pytest.approx(0.92)
        assert data["pass_rate"] == pytest.approx(0.9)

    def test_update_violations(self, client):
        run = _create_run(client)
        violations = [
            {"metric": "pass_rate", "threshold": 0.8, "actual": 0.6, "message": "too low"}
        ]
        resp = client.patch(
            f"/runs/{run['id']}", json={"gate_passed": False, "violations": violations}
        )
        data = resp.json()
        assert data["gate_passed"] is False
        assert len(data["violations"]) == 1

    def test_update_summary_blob(self, client):
        run = _create_run(client)
        summary = {"suite": "groundedness", "total": 5, "mean_score": 0.8}
        resp = client.patch(f"/runs/{run['id']}", json={"summary": summary})
        assert resp.json()["summary"]["total"] == 5

    def test_404_on_missing(self, client):
        resp = client.patch(f"/runs/{uuid.uuid4()}", json={"status": "running"})
        assert resp.status_code == 404

    def test_partial_update_preserves_other_fields(self, client):
        run = _create_run(client, suite="refusal")
        client.patch(f"/runs/{run['id']}", json={"status": "running"})
        data = client.get(f"/runs/{run['id']}").json()
        assert data["suite"] == "refusal"  # unchanged
        assert data["status"] == "running"  # updated


# ── DELETE /runs/{id} ─────────────────────────────────────────────────────────


class TestDeleteRun:
    def test_deletes_run(self, client):
        run = _create_run(client)
        resp = client.delete(f"/runs/{run['id']}")
        assert resp.status_code == 204
        assert client.get(f"/runs/{run['id']}").status_code == 404

    def test_404_on_missing(self, client):
        resp = client.delete(f"/runs/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_cascades_to_results(self, client):
        run = _create_run(client)
        client.post(
            f"/runs/{run['id']}/results/bulk",
            json={"results": [_result_payload()]},
        )
        client.delete(f"/runs/{run['id']}")
        # Confirm run gone
        assert client.get(f"/runs/{run['id']}").status_code == 404


# ── POST /runs/{id}/results/bulk ──────────────────────────────────────────────


class TestBulkCreateResults:
    def test_inserts_multiple_results(self, client):
        run = _create_run(client)
        payload = {
            "results": [
                _result_payload(verdict="pass", score=1.0),
                _result_payload(verdict="fail", score=0.0),
                _result_payload(verdict="partial", score=0.5),
            ]
        }
        resp = client.post(f"/runs/{run['id']}/results/bulk", json=payload)
        assert resp.status_code == 201
        assert resp.json()["inserted"] == 3

    def test_results_visible_after_insert(self, client):
        run = _create_run(client)
        client.post(
            f"/runs/{run['id']}/results/bulk",
            json={"results": [_result_payload(verdict="fail", score=0.1)]},
        )
        data = client.get(f"/runs/{run['id']}/results").json()
        assert data["total"] == 1
        assert data["items"][0]["verdict"] == "fail"

    def test_404_on_missing_run(self, client):
        resp = client.post(
            f"/runs/{uuid.uuid4()}/results/bulk",
            json={"results": [_result_payload()]},
        )
        assert resp.status_code == 404

    def test_judge_error_results_stored(self, client):
        run = _create_run(client)
        client.post(
            f"/runs/{run['id']}/results/bulk",
            json={"results": [_result_payload(verdict="error", score=0.0, judge_error=True)]},
        )
        items = client.get(f"/runs/{run['id']}/results").json()["items"]
        assert items[0]["judge_error"] is True


# ── GET /runs/{id}/results ────────────────────────────────────────────────────


class TestListResults:
    def _seed(self, client, run_id: str, verdicts: list[str]) -> None:
        results = [_result_payload(verdict=v) for v in verdicts]
        client.post(f"/runs/{run_id}/results/bulk", json={"results": results})

    def test_lists_all_results(self, client):
        run = _create_run(client)
        self._seed(client, run["id"], ["pass", "pass", "fail"])
        data = client.get(f"/runs/{run['id']}/results").json()
        assert data["total"] == 3

    def test_filter_by_verdict(self, client):
        run = _create_run(client)
        self._seed(client, run["id"], ["pass", "fail", "fail"])
        data = client.get(f"/runs/{run['id']}/results?verdict=fail").json()
        assert data["total"] == 2
        assert all(r["verdict"] == "fail" for r in data["items"])

    def test_filter_by_severity(self, client):
        run = _create_run(client)
        results = [
            _result_payload(severity="critical"),
            _result_payload(severity="medium"),
        ]
        client.post(f"/runs/{run['id']}/results/bulk", json={"results": results})
        data = client.get(f"/runs/{run['id']}/results?severity=critical").json()
        assert data["total"] == 1

    def test_filter_by_judge_error(self, client):
        run = _create_run(client)
        results = [
            _result_payload(judge_error=True, verdict="error", score=0.0),
            _result_payload(judge_error=False),
        ]
        client.post(f"/runs/{run['id']}/results/bulk", json={"results": results})
        data = client.get(f"/runs/{run['id']}/results?judge_error=true").json()
        assert data["total"] == 1

    def test_ordered_by_score_ascending(self, client):
        run = _create_run(client)
        results = [
            _result_payload(score=0.9),
            _result_payload(score=0.1),
            _result_payload(score=0.5),
        ]
        client.post(f"/runs/{run['id']}/results/bulk", json={"results": results})
        items = client.get(f"/runs/{run['id']}/results").json()["items"]
        scores = [r["score"] for r in items]
        assert scores == sorted(scores)

    def test_pagination(self, client):
        run = _create_run(client)
        self._seed(client, run["id"], ["pass"] * 10)
        resp = client.get(f"/runs/{run['id']}/results?skip=0&limit=4")
        assert len(resp.json()["items"]) == 4

    def test_404_on_missing_run(self, client):
        resp = client.get(f"/runs/{uuid.uuid4()}/results")
        assert resp.status_code == 404


# ── GET /runs/{id}/results/{rid} ──────────────────────────────────────────────


class TestGetResult:
    def test_returns_single_result(self, client):
        run = _create_run(client)
        client.post(
            f"/runs/{run['id']}/results/bulk",
            json={"results": [_result_payload(score=0.75, verdict="partial")]},
        )
        items = client.get(f"/runs/{run['id']}/results").json()["items"]
        result_id = items[0]["id"]

        resp = client.get(f"/runs/{run['id']}/results/{result_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["score"] == pytest.approx(0.75)
        assert data["verdict"] == "partial"

    def test_404_on_missing_result(self, client):
        run = _create_run(client)
        resp = client.get(f"/runs/{run['id']}/results/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_404_on_wrong_run(self, client):
        """Result exists but belongs to a different run."""
        run1 = _create_run(client)
        run2 = _create_run(client)
        client.post(
            f"/runs/{run1['id']}/results/bulk",
            json={"results": [_result_payload()]},
        )
        items = client.get(f"/runs/{run1['id']}/results").json()["items"]
        result_id = items[0]["id"]

        # Try to fetch run1's result under run2 — should 404
        resp = client.get(f"/runs/{run2['id']}/results/{result_id}")
        assert resp.status_code == 404

    def test_details_blob_preserved(self, client):
        run = _create_run(client)
        details = {"checks": {"json_valid": True, "required_fields_present": False}}
        client.post(
            f"/runs/{run['id']}/results/bulk",
            json={"results": [_result_payload(details=details)]},
        )
        items = client.get(f"/runs/{run['id']}/results").json()["items"]
        assert items[0]["details"]["checks"]["json_valid"] is True
