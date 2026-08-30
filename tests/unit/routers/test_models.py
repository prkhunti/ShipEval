from __future__ import annotations


def test_model_catalog_exposes_availability_without_credentials(client) -> None:
    response = client.get("/models")

    assert response.status_code == 200
    payload = response.json()
    assert payload["default"] == "mock::mock"
    by_id = {item["id"]: item for item in payload["items"]}
    assert by_id["mock::mock"]["configured"] is True
    assert by_id["mock::mock"]["local"] is True
    assert by_id["ollama::qwen2.5:1.5b-instruct"]["local"] is True
    assert set(by_id["openai::gpt-4.1-mini"]) == {
        "id",
        "provider",
        "model",
        "local",
        "configured",
        "reason",
    }
