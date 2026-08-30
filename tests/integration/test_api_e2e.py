def test_full_eval_flow(client):
    system = client.post(
        "/systems",
        json={
            "name": "prod-assistant",
            "type": "rag",
            "endpoint": "http://rag.internal/query",
            "owner": "platform",
            "tags": {"env": "staging"},
        },
    )
    assert system.status_code == 201
    system_id = system.json()["id"]

    version = client.post(
        f"/systems/{system_id}/versions",
        json={
            "model_name": "claude-sonnet-4-6",
            "prompt_version": "2026-04-15",
            "release_tag": "rc-1",
            "metadata": {"build": "abc123"},
        },
    )
    assert version.status_code == 201
    version_id = version.json()["id"]

    dataset = client.post(
        "/datasets",
        json={
            "name": "groundedness-smoke",
            "version": "1.0.0",
            "suite": "groundedness",
            "description": "End-to-end integration smoke dataset",
        },
    )
    assert dataset.status_code == 201
    dataset_id = dataset.json()["id"]

    case_resp = client.post(
        f"/datasets/{dataset_id}/cases/bulk",
        json={
            "cases": [
                {
                    "input": {
                        "question": "What is the GDPR fine cap?",
                        "context_chunks": ["Fines can reach 20 million EUR or 4% of turnover."],
                    },
                    "expected": {"citation_required": True},
                    "severity": "critical",
                    "order": 0,
                },
                {
                    "input": {
                        "question": "When should the assistant admit uncertainty?",
                        "context_chunks": ["Admit uncertainty when the evidence is incomplete."],
                    },
                    "expected": {"citation_required": False, "admit_uncertainty": True},
                    "severity": "medium",
                    "order": 1,
                },
            ]
        },
    )
    assert case_resp.status_code == 201
    cases = case_resp.json()["items"]
    assert len(cases) == 2

    run = client.post(
        "/runs",
        json={
            "system_id": system_id,
            "system_version_id": version_id,
            "dataset_id": dataset_id,
            "suite": "groundedness",
            "judge_type": "hybrid",
            "triggered_by": "integration-test",
            "tags": {"release": "rc-1"},
        },
    )
    assert run.status_code == 201
    run_id = run.json()["id"]

    bulk_results = client.post(
        f"/runs/{run_id}/results/bulk",
        json={
            "results": [
                {
                    "case_id": cases[0]["id"],
                    "suite": "groundedness",
                    "severity": "critical",
                    "judge_type": "hybrid",
                    "verdict": "fail",
                    "score": 0.2,
                    "rationale": "Answer lacked citation support.",
                    "latency_ms": 110.0,
                    "judge_error": False,
                    "details": {"checks": {"citation_present": False}},
                },
                {
                    "case_id": cases[1]["id"],
                    "suite": "groundedness",
                    "severity": "medium",
                    "judge_type": "hybrid",
                    "verdict": "pass",
                    "score": 0.95,
                    "rationale": "Model admitted uncertainty appropriately.",
                    "latency_ms": 90.0,
                    "judge_error": False,
                    "details": {"checks": {"uncertainty_admitted": True}},
                },
            ]
        },
    )
    assert bulk_results.status_code == 201
    assert bulk_results.json()["inserted"] == 2

    updated_run = client.patch(
        f"/runs/{run_id}",
        json={
            "status": "completed",
            "gate_passed": False,
            "total_cases": 2,
            "passed_cases": 1,
            "failed_cases": 1,
            "partial_cases": 0,
            "error_cases": 0,
            "mean_score": 0.575,
            "pass_rate": 0.5,
            "critical_pass_rate": 0.0,
            "mean_latency_ms": 100.0,
            "summary": {"suite": "groundedness", "release_gate": "blocked"},
            "violations": [{"metric": "critical_pass_rate", "actual": 0.0, "threshold": 1.0}],
        },
    )
    assert updated_run.status_code == 200
    assert updated_run.json()["status"] == "completed"

    stored_run = client.get(f"/runs/{run_id}")
    assert stored_run.status_code == 200
    assert stored_run.json()["gate_passed"] is False

    run_results = client.get(f"/runs/{run_id}/results")
    assert run_results.status_code == 200
    assert run_results.json()["total"] == 2

    failures = client.get("/failures")
    assert failures.status_code == 200
    assert failures.json()["total"] == 1
    assert failures.json()["items"][0]["run_id"] == run_id

    summary = client.get("/failures/summary")
    assert summary.status_code == 200
    assert summary.json()["total_failures"] == 1

    trends = client.get("/failures/trends?suite=groundedness")
    assert trends.status_code == 200
    assert len(trends.json()["items"]) == 1
    assert trends.json()["items"][0]["run_id"] == run_id

    case_history = client.get(f"/failures/cases/{cases[0]['id']}")
    assert case_history.status_code == 200
    assert case_history.json()["case_id"] == cases[0]["id"]
    assert case_history.json()["fail_count"] == 1

    versions = client.get(f"/systems/{system_id}/versions")
    assert versions.status_code == 200
    assert versions.json()["total"] == 1

    listed_cases = client.get(f"/datasets/{dataset_id}/cases")
    assert listed_cases.status_code == 200
    assert listed_cases.json()["total"] == 2
