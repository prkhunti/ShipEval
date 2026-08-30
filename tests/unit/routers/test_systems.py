"""Unit tests for the /systems registry endpoints."""

import pytest


@pytest.fixture
def system_payload():
    return {
        "name": "regintel-v1",
        "type": "rag",
        "endpoint": "http://localhost:9000/query",
        "owner": "platform-team",
        "description": "Document intelligence RAG service",
        "tags": {"env": "staging"},
    }


# ── System CRUD ───────────────────────────────────────────────────────────────


def test_create_system(client, system_payload):
    resp = client.post("/systems", json=system_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "regintel-v1"
    assert data["type"] == "rag"
    assert "id" in data


def test_create_system_duplicate_name(client, system_payload):
    client.post("/systems", json=system_payload)
    resp = client.post("/systems", json=system_payload)
    assert resp.status_code == 409


def test_list_systems_empty(client):
    resp = client.get("/systems")
    assert resp.status_code == 200
    assert resp.json() == {"total": 0, "items": []}


def test_list_systems(client, system_payload):
    client.post("/systems", json=system_payload)
    resp = client.get("/systems")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_list_systems_filter_by_type(client, system_payload):
    client.post("/systems", json=system_payload)
    client.post("/systems", json={**system_payload, "name": "model-a", "type": "model"})
    resp = client.get("/systems?type=rag")
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["type"] == "rag"


def test_get_system(client, system_payload):
    created = client.post("/systems", json=system_payload).json()
    resp = client.get(f"/systems/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]


def test_get_system_not_found(client):
    resp = client.get("/systems/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_update_system(client, system_payload):
    created = client.post("/systems", json=system_payload).json()
    resp = client.patch(f"/systems/{created['id']}", json={"owner": "ml-team"})
    assert resp.status_code == 200
    assert resp.json()["owner"] == "ml-team"


def test_delete_system(client, system_payload):
    created = client.post("/systems", json=system_payload).json()
    resp = client.delete(f"/systems/{created['id']}")
    assert resp.status_code == 204
    resp = client.get(f"/systems/{created['id']}")
    assert resp.status_code == 404


# ── System Versions ───────────────────────────────────────────────────────────


@pytest.fixture
def system_id(client, system_payload):
    return client.post("/systems", json=system_payload).json()["id"]


@pytest.fixture
def version_payload():
    return {
        "model_name": "claude-sonnet-4-6",
        "prompt_version": "v2.1",
        "release_tag": "rc-2025-04-14",
        "metadata": {"notes": "added citation check"},
    }


def test_create_version(client, system_id, version_payload):
    resp = client.post(f"/systems/{system_id}/versions", json=version_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["system_id"] == system_id
    assert data["model_name"] == "claude-sonnet-4-6"


def test_list_versions(client, system_id, version_payload):
    client.post(f"/systems/{system_id}/versions", json=version_payload)
    client.post(f"/systems/{system_id}/versions", json={**version_payload, "release_tag": "rc-2"})
    resp = client.get(f"/systems/{system_id}/versions")
    assert resp.json()["total"] == 2


def test_get_version(client, system_id, version_payload):
    created = client.post(f"/systems/{system_id}/versions", json=version_payload).json()
    resp = client.get(f"/systems/{system_id}/versions/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]


def test_delete_version(client, system_id, version_payload):
    created = client.post(f"/systems/{system_id}/versions", json=version_payload).json()
    resp = client.delete(f"/systems/{system_id}/versions/{created['id']}")
    assert resp.status_code == 204
    resp = client.get(f"/systems/{system_id}/versions/{created['id']}")
    assert resp.status_code == 404


def test_delete_system_cascades_versions(client, system_id, version_payload):
    client.post(f"/systems/{system_id}/versions", json=version_payload)
    client.delete(f"/systems/{system_id}")
    # System is gone so versions route returns 404
    resp = client.get(f"/systems/{system_id}/versions")
    assert resp.status_code == 404
