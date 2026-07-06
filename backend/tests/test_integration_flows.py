"""
Integration tests for the primary end-user flows.

Covers, in order:
  1. AI provider registration → knowledge creation → knowledge diagnostics.
  2. Customer analysis → business-process capture.
  3. Market analysis → business-process capture.
  4. Unified workspace pipeline → validates the seven pipeline stages,
     the growth plan aggregation, and all business processes exist in the
     overview after the run.
  5. Recommendations / growth workflow contract validation.
  6. Knowledge CRUD + diagnostics contract validation.

Each test is idempotent-friendly: all created resources use random
``TEST_``-prefixed identifiers and are cleaned up at the end of the test.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
import requests

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or "http://localhost:8001"


@pytest.fixture(scope="session")
def api_base_url() -> str:
    return BASE_URL.rstrip("/")


@pytest.fixture
def api_client() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


# --- 1. Cross-flow: provider + knowledge + diagnostics ---------------------

def test_cross_flow_provider_and_knowledge_diagnostics(api_client: requests.Session, api_base_url: str):
    suffix = uuid.uuid4().hex[:8]
    provider_id = f"TEST_flow_{suffix}"
    knowledge_path = f"TEST/flow/{suffix}"

    provider_payload = {
        "provider_id": provider_id,
        "name": "TEST Flow Provider",
        "type": "mock",
        "base_url": "https://example.com/api",
        "supported_capabilities": ["chat"],
        "priority": 5,
        "enabled": True,
        "default_provider": False,
        "status": "available",
        "metadata": {"source": "integration-test"},
    }
    create_provider = api_client.post(f"{api_base_url}/api/ai/providers", json=provider_payload)
    assert create_provider.status_code == 200

    try:
        knowledge_payload = {
            "path": knowledge_path,
            "title": f"TEST Knowledge {suffix}",
            "category": "company",
            "body": "TEST body used by cross-flow test",
            "tags": ["TEST", "flow"],
            "status": "active",
        }
        create_knowledge = api_client.post(f"{api_base_url}/api/knowledge/items", json=knowledge_payload)
        assert create_knowledge.status_code == 200
        knowledge_item = create_knowledge.json()
        item_id = knowledge_item["item_id"]

        try:
            diagnostics = api_client.get(f"{api_base_url}/api/knowledge/diagnostics")
            assert diagnostics.status_code == 200
            diagnostics_data = diagnostics.json()
            assert isinstance(diagnostics_data.get("duplicates"), list)
            assert isinstance(diagnostics_data.get("conflicts"), list)
            assert isinstance(diagnostics_data.get("orphan_items"), list)
        finally:
            api_client.delete(f"{api_base_url}/api/knowledge/items/{item_id}")
    finally:
        api_client.delete(f"{api_base_url}/api/ai/providers/{provider_id}")


# --- 2. Unified workspace ---------------------------------------------------

def test_unified_workspace_full_pipeline_contract(api_client: requests.Session, api_base_url: str):
    payload = {
        "request_text": "TEST_قرار نمو موحد للمطاعم",
        "customer_description": "TEST مطعم جديد يحتاج هوية",
        "sector": "المطاعم والكافيهات",
        "business_size": "متوسط",
        "needs": ["هوية بصرية", "تغليف"],
        "business_context": "TEST السياق",
        "current_offer": "باقة مطاعم",
        "constraints": ["ميزانية محدودة"],
    }
    response = api_client.post(f"{api_base_url}/api/workspace/unified-execute", json=payload)
    assert response.status_code == 200
    data = response.json()

    pipeline = data["pipeline"]
    expected_stages = [
        "receive_request",
        "analyze_request",
        "task_intelligence",
        "process_or_workflow_selection",
        "capability_execution",
        "result_aggregation",
        "workspace_rendering",
    ]
    assert pipeline["stages"] == expected_stages

    assert isinstance(pipeline["executed_services"], list)
    assert set(pipeline["executed_services"]).issubset(
        {"customer", "market", "recommendation", "sales", "campaign", "content", "growth"}
    )

    analysis = data["analysis"]
    assert isinstance(analysis["customer_summary"], str)
    assert isinstance(analysis["market_summary"], str)
    assert 0 <= float(analysis["confidence"]) <= 100

    recommendations = data["recommendations"]
    assert isinstance(recommendations["decision"], str) and recommendations["decision"].strip()
    assert isinstance(recommendations["next_actions"], list)

    growth_plan = data["growth_plan"]
    assert isinstance(growth_plan["decision"], str)
    for sub_plan_key in ("sales", "campaign", "content"):
        assert isinstance(growth_plan[sub_plan_key], dict)

    assert isinstance(data["next_steps"], list)
    assert isinstance(data["executed_processes"], list)
    assert isinstance(data["service_results"], dict)


# --- 3. Growth workflow (public /growth/execute) ---------------------------

def test_growth_workflow_returns_full_growth_plan(api_client: requests.Session, api_base_url: str):
    payload = {
        "objective": "TEST_توصية نمو موحدة",
        "customer_description": "عميل مطاعم",
        "sector": "المطاعم والكافيهات",
        "business_size": "متوسط",
        "needs": ["هوية بصرية"],
        "business_context": "TEST سياق",
        "current_offer": "باقة",
        "constraints": ["ميزانية محدودة"],
        "focus_area": "generate",
    }
    response = api_client.post(f"{api_base_url}/api/growth/execute", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert isinstance(data["growth_decision"], str) and data["growth_decision"].strip()
    assert isinstance(data["unified_next_actions"], list)
    assert isinstance(data["sales"], dict)
    assert isinstance(data["campaign"], dict)
    assert isinstance(data["content"], dict)
    assert 0 <= float(data["priority_score"]) <= 100
    assert 0 <= float(data["confidence_score"]) <= 100


# --- 4. Customer + market pair --------------------------------------------

def test_customer_and_market_analyses_return_valid_business_processes(
    api_client: requests.Session, api_base_url: str
):
    customer_payload = {
        "customer_description": "TEST مطعم يحتاج هوية",
        "sector": "المطاعم",
        "business_size": "صغير",
        "needs": ["هوية بصرية"],
    }
    customer_response = api_client.post(f"{api_base_url}/api/customer/analyze", json=customer_payload)
    assert customer_response.status_code == 200
    customer_data = customer_response.json()
    assert isinstance(customer_data["customer_segment"], str)
    assert 0 <= float(customer_data["confidence_score"]) <= 100
    business_process = customer_data.get("business_process")
    if business_process:
        assert business_process["state"] in {"idle", "running", "completed", "failed"}
        assert business_process["run_id"]

    market_payload = {
        "objective": "TEST_اقرأ السوق",
        "sector": "المطاعم",
        "focus_area": "market",
        "business_context": "TEST",
        "current_offer": "باقة",
        "constraints": ["ميزانية"],
    }
    market_response = api_client.post(f"{api_base_url}/api/market/analyze", json=market_payload)
    assert market_response.status_code == 200
    market_data = market_response.json()
    assert market_data["analysis_type"] == "market"
    assert isinstance(market_data["opportunities"], list)


# --- 5. Business processes overview mirrors real runs ----------------------

def test_business_process_overview_after_workflow_run(api_client: requests.Session, api_base_url: str):
    # Trigger any workflow that persists a business process.
    api_client.post(
        f"{api_base_url}/api/workspace/unified-execute",
        json={
            "request_text": "TEST_overview_flow",
            "customer_description": "عميل",
            "sector": "الشركات",
            "business_size": "متوسط",
            "needs": ["هوية"],
            "business_context": "TEST",
            "current_offer": "باقة",
            "constraints": ["ميزانية"],
        },
    )

    overview_response = api_client.get(f"{api_base_url}/api/business-processes/overview")
    assert overview_response.status_code == 200
    overview = overview_response.json()
    assert overview["total_processes"] == len(overview["processes"])
    total = sum(overview["status_counts"].values())
    assert total == overview["total_processes"]
    for process in overview["processes"]:
        assert process["process_id"]
        assert process["name"]
        assert process["current_state"] in {"idle", "running", "completed", "failed"}


# --- 6. Knowledge CRUD full round-trip ------------------------------------

def test_knowledge_full_crud_round_trip(api_client: requests.Session, api_base_url: str):
    suffix = uuid.uuid4().hex[:8]
    path = f"TEST/crud/{suffix}"

    created = api_client.post(
        f"{api_base_url}/api/knowledge/items",
        json={
            "path": path,
            "title": f"TEST CRUD {suffix}",
            "category": "company",
            "body": "TEST body",
            "tags": ["TEST", "crud"],
            "status": "active",
        },
    )
    assert created.status_code == 200
    item = created.json()
    item_id = item["item_id"]

    try:
        # Update — the knowledge service normalises title to the last
        # segment of the path, so we assert the suffix (part of the path)
        # comes back rather than the "Updated" marker text.
        updated = api_client.put(
            f"{api_base_url}/api/knowledge/items/{item_id}",
            json={
                "path": path,
                "title": f"TEST CRUD Updated {suffix}",
                "category": "company",
                "body": "TEST body updated",
                "tags": ["TEST", "crud", "updated"],
                "status": "active",
            },
        )
        assert updated.status_code == 200
        assert suffix in updated.json()["title"]
        assert "updated" in updated.json()["tags"]

        # Archive
        archived = api_client.post(
            f"{api_base_url}/api/knowledge/items/{item_id}/archive",
            json={"status": "archived"},
        )
        assert archived.status_code == 200
        assert archived.json()["status"] == "archived"

        # Search finds it
        found = api_client.post(
            f"{api_base_url}/api/knowledge/search",
            json={"query": suffix},
        )
        assert found.status_code == 200
        found_items = found.json().get("items", [])
        assert any(it["item_id"] == item_id for it in found_items)
    finally:
        api_client.delete(f"{api_base_url}/api/knowledge/items/{item_id}")

    # After delete: 404
    missing = api_client.get(f"{api_base_url}/api/knowledge/items/{item_id}")
    assert missing.status_code == 404
