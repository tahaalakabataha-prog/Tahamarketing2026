"""AI provider management and customer analysis regression tests."""

import os
import uuid

import pytest
import requests


# Fall back to the local FastAPI server so `pytest` runs by default in dev.
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or "http://localhost:8001"


@pytest.fixture(scope="session")
def api_base_url() -> str:
    return BASE_URL.rstrip("/")


@pytest.fixture
def api_client() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


def _provider_payload(provider_id: str, *, priority: int = 10, default_provider: bool = False) -> dict:
    return {
        "provider_id": provider_id,
        "name": f"TEST Provider {provider_id}",
        "type": "mock",
        "base_url": "https://example.com/api",
        "supported_capabilities": ["chat"],
        "priority": priority,
        "enabled": True,
        "default_provider": default_provider,
        "status": "available",
        "metadata": {"source": "pytest"},
    }


# Provider CRUD + control endpoints
class TestAIProviderEndpoints:
    def test_provider_crud_controls_selection_and_routing(self, api_client: requests.Session, api_base_url: str):
        suffix = uuid.uuid4().hex[:8]
        provider_a = f"TEST_api_a_{suffix}"
        provider_b = f"TEST_api_b_{suffix}"

        create_a = api_client.post(f"{api_base_url}/api/ai/providers", json=_provider_payload(provider_a, priority=5))
        assert create_a.status_code == 200
        created_a = create_a.json()
        assert created_a["provider_id"] == provider_a
        assert created_a["status"] == "available"
        assert "chat" in created_a["supported_capabilities"]

        create_b = api_client.post(
            f"{api_base_url}/api/ai/providers",
            json=_provider_payload(provider_b, priority=20, default_provider=True),
        )
        assert create_b.status_code == 200
        created_b = create_b.json()
        assert created_b["provider_id"] == provider_b
        assert created_b["default_provider"] is True

        listed = api_client.get(f"{api_base_url}/api/ai/providers")
        assert listed.status_code == 200
        all_providers = listed.json()
        by_id = {item["provider_id"]: item for item in all_providers}
        assert provider_a in by_id and provider_b in by_id
        assert by_id[provider_a]["name"].startswith("TEST Provider")

        update_a_payload = _provider_payload(provider_a, priority=8)
        update_a_payload["name"] = f"TEST Updated {provider_a}"
        updated_a = api_client.put(f"{api_base_url}/api/ai/providers/{provider_a}", json=update_a_payload)
        assert updated_a.status_code == 200
        updated_a_data = updated_a.json()
        assert updated_a_data["provider_id"] == provider_a
        assert updated_a_data["name"] == f"TEST Updated {provider_a}"

        disable_a = api_client.post(f"{api_base_url}/api/ai/providers/{provider_a}/disable")
        assert disable_a.status_code == 200
        disabled_a_data = disable_a.json()
        assert disabled_a_data["enabled"] is False
        assert disabled_a_data["status"] == "disabled"

        enable_a = api_client.post(f"{api_base_url}/api/ai/providers/{provider_a}/enable")
        assert enable_a.status_code == 200
        enabled_a_data = enable_a.json()
        assert enabled_a_data["enabled"] is True
        assert enabled_a_data["status"] == "available"

        reprioritized_a = api_client.post(
            f"{api_base_url}/api/ai/providers/{provider_a}/priority",
            json={"priority": 2},
        )
        assert reprioritized_a.status_code == 200
        reprioritized_a_data = reprioritized_a.json()
        assert reprioritized_a_data["priority"] == 2

        make_default_a = api_client.post(f"{api_base_url}/api/ai/providers/{provider_a}/default")
        assert make_default_a.status_code == 200
        default_a_data = make_default_a.json()
        assert default_a_data["default_provider"] is True
        assert default_a_data["enabled"] is True

        listed_after_default = api_client.get(f"{api_base_url}/api/ai/providers")
        assert listed_after_default.status_code == 200
        by_id_after_default = {item["provider_id"]: item for item in listed_after_default.json()}
        assert by_id_after_default[provider_a]["default_provider"] is True
        assert by_id_after_default[provider_b]["default_provider"] is False

        validate_bad = api_client.post(
            f"{api_base_url}/api/ai/providers/validate",
            json={
                "provider_id": f"TEST_invalid_{suffix}",
                "name": "Bad Provider",
                "type": "mock",
                "supported_capabilities": [],
                "priority": 1,
                "enabled": True,
                "default_provider": False,
                "status": "broken",
                "metadata": {},
            },
        )
        assert validate_bad.status_code == 200
        validation_bad_data = validate_bad.json()
        assert validation_bad_data["valid"] is False
        assert any("supported capability" in err.lower() for err in validation_bad_data["errors"])

        validate_good = api_client.post(
            f"{api_base_url}/api/ai/providers/validate",
            json=_provider_payload(f"TEST_valid_{suffix}", priority=3),
        )
        assert validate_good.status_code == 200
        validation_good_data = validate_good.json()
        assert validation_good_data["valid"] is True
        assert validation_good_data["errors"] == []

        conn_test = api_client.post(
            f"{api_base_url}/api/ai/providers/test-connection",
            json={"provider_id": provider_a, "capability": "chat", "operation_name": "pytest_connection"},
        )
        assert conn_test.status_code == 200
        conn_data = conn_test.json()
        assert conn_data["provider_id"] == provider_a
        assert conn_data["success"] is True
        assert conn_data["routing_plan"]["selected_provider"] == provider_a

        selected = api_client.get(f"{api_base_url}/api/ai/providers/select/chat")
        assert selected.status_code == 200
        selected_data = selected.json()
        assert selected_data["capability"] == "chat"
        assert selected_data["selected_provider_id"] == provider_a
        assert provider_a in selected_data["candidate_provider_ids"]

        routing = api_client.get(f"{api_base_url}/api/ai/providers/routing-plan/chat")
        assert routing.status_code == 200
        routing_data = routing.json()
        assert routing_data["capability"] == "chat"
        assert routing_data["selected_provider"] == provider_a
        assert provider_a in routing_data["candidate_providers"]

        delete_b = api_client.delete(f"{api_base_url}/api/ai/providers/{provider_b}")
        assert delete_b.status_code == 200
        delete_b_data = delete_b.json()
        assert delete_b_data["deleted"] is True
        assert delete_b_data["provider_id"] == provider_b

        delete_a = api_client.delete(f"{api_base_url}/api/ai/providers/{provider_a}")
        assert delete_a.status_code == 200
        delete_a_data = delete_a.json()
        assert delete_a_data["deleted"] is True
        assert delete_a_data["provider_id"] == provider_a

        listed_after_delete = api_client.get(f"{api_base_url}/api/ai/providers")
        assert listed_after_delete.status_code == 200
        remaining_ids = [item["provider_id"] for item in listed_after_delete.json()]
        assert provider_a not in remaining_ids
        assert provider_b not in remaining_ids


# Regression check for existing customer endpoint
def test_customer_analyze_regression(api_client: requests.Session, api_base_url: str):
    payload = {
        "customer_description": "عميل شركة متوسطة يحتاج هوية بصرية ومطبوعات سريعة",
        "sector": "الشركات",
        "business_size": "متوسطة",
        "needs": ["هوية بصرية", "مطبوعات"],
    }
    response = api_client.post(f"{api_base_url}/api/customer/analyze", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["customer_segment"]
    assert isinstance(data["recommended_services"], list)
    assert isinstance(data["confidence_score"], (int, float))
    assert 0 <= float(data["confidence_score"]) <= 100
    assert data["core_intelligence_request_id"]


# Error handling checks for missing/non-existent resources
def test_provider_not_found_paths(api_client: requests.Session, api_base_url: str):
    missing_id = f"TEST_missing_{uuid.uuid4().hex[:8]}"

    update_payload = _provider_payload(missing_id)
    update_response = api_client.put(f"{api_base_url}/api/ai/providers/{missing_id}", json=update_payload)
    assert update_response.status_code == 404
    assert "not found" in update_response.json()["detail"].lower()

    enable_response = api_client.post(f"{api_base_url}/api/ai/providers/{missing_id}/enable")
    assert enable_response.status_code == 404
    assert "not found" in enable_response.json()["detail"].lower()

    default_response = api_client.post(f"{api_base_url}/api/ai/providers/{missing_id}/default")
    assert default_response.status_code == 404
    assert "not found" in default_response.json()["detail"].lower()

    conn_response = api_client.post(
        f"{api_base_url}/api/ai/providers/test-connection",
        json={"provider_id": missing_id, "capability": "chat", "operation_name": "missing_provider"},
    )
    assert conn_response.status_code == 404
    assert "not found" in conn_response.json()["detail"].lower()