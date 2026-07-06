"""Release-candidate API coverage for unified workspace and core platform flows."""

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


# Health, platform summary, and process read endpoints
def test_platform_summary_endpoints(api_client: requests.Session, api_base_url: str):
    health = api_client.get(f"{api_base_url}/api/health")
    assert health.status_code == 200
    health_data = health.json()
    assert health_data["status"] == "ok"
    assert isinstance(health_data.get("service"), str)

    catalog = api_client.get(f"{api_base_url}/api/core-intelligence/catalog")
    assert catalog.status_code == 200
    catalog_data = catalog.json()
    assert isinstance(catalog_data.get("engines"), list)
    assert isinstance(catalog_data.get("knowledge_files"), list)

    process_overview = api_client.get(f"{api_base_url}/api/business-processes/overview")
    assert process_overview.status_code == 200
    process_overview_data = process_overview.json()
    assert "total_processes" in process_overview_data
    assert "status_counts" in process_overview_data
    assert isinstance(process_overview_data.get("processes"), list)

    processes = api_client.get(f"{api_base_url}/api/business-processes")
    assert processes.status_code == 200
    processes_data = processes.json()
    assert isinstance(processes_data, list)


# Customer and market intelligence endpoints
def test_customer_and_market_analyze_contracts(api_client: requests.Session, api_base_url: str):
    customer_payload = {
        "customer_description": "TEST_شركة ناشئة تحتاج هوية بصرية ومطبوعات",
        "sector": "الشركات",
        "business_size": "صغير",
        "needs": ["هوية بصرية", "مطبوعات تجارية"],
    }
    customer_response = api_client.post(f"{api_base_url}/api/customer/analyze", json=customer_payload)
    assert customer_response.status_code == 200
    customer_data = customer_response.json()
    assert isinstance(customer_data.get("customer_segment"), str)
    assert isinstance(customer_data.get("recommended_services"), list)
    assert isinstance(customer_data.get("customer_action_plan"), list)

    market_payload = {
        "objective": "TEST_تحليل السوق لتحديد قرار نمو مناسب",
        "sector": "المطاعم والكافيهات",
        "focus_area": "market",
        "business_context": "شركة متوسطة تريد التوسع",
        "current_offer": "باقة متكاملة",
        "constraints": ["ميزانية محدودة"],
    }
    market_response = api_client.post(f"{api_base_url}/api/market/analyze", json=market_payload)
    assert market_response.status_code == 200
    market_data = market_response.json()
    assert market_data.get("analysis_type") == "market"
    assert isinstance(market_data.get("recommended_decision"), str)
    assert isinstance(market_data.get("opportunities"), list)


# Unified workspace and growth workflow execution
def test_unified_workspace_and_growth_execute(api_client: requests.Session, api_base_url: str):
    unified_payload = {
        "request_text": "TEST_نحتاج خطة تشغيلية موحدة لإطلاق عرض قطاع المطاعم",
        "customer_description": "مطعم جديد يريد هوية واضحة وتغليف",
        "sector": "المطاعم والكافيهات",
        "business_size": "متوسط",
        "needs": ["هوية بصرية", "تغليف", "قوائم"],
        "business_context": "الافتتاح خلال شهر",
        "current_offer": "باقة مطاعم",
        "constraints": ["ميزانية محدودة"],
    }
    unified_response = api_client.post(f"{api_base_url}/api/workspace/unified-execute", json=unified_payload)
    assert unified_response.status_code == 200
    unified_data = unified_response.json()
    assert isinstance(unified_data.get("pipeline"), dict)
    assert isinstance(unified_data.get("analysis"), dict)
    assert isinstance(unified_data.get("recommendations"), dict)
    assert isinstance(unified_data.get("growth_plan"), dict)
    assert isinstance(unified_data.get("next_steps"), list)

    growth_payload = {
        "objective": "TEST_نريد توصية نمو موحدة",
        "customer_description": "عميل مطاعم جديد",
        "sector": "المطاعم والكافيهات",
        "business_size": "متوسط",
        "needs": ["هوية بصرية", "تغليف"],
        "business_context": "إطلاق فرع جديد",
        "current_offer": "باقة شاملة",
        "constraints": ["ميزانية محدودة"],
        "focus_area": "generate",
    }
    growth_response = api_client.post(f"{api_base_url}/api/growth/execute", json=growth_payload)
    assert growth_response.status_code == 200
    growth_data = growth_response.json()
    assert isinstance(growth_data.get("growth_decision"), str)
    assert isinstance(growth_data.get("unified_next_actions"), list)
    assert isinstance(growth_data.get("sales"), dict)
    assert isinstance(growth_data.get("campaign"), dict)
    assert isinstance(growth_data.get("content"), dict)


# Knowledge load and CRUD persistence checks
def test_knowledge_load_and_crud_persistence(api_client: requests.Session, api_base_url: str):
    collection_response = api_client.get(f"{api_base_url}/api/knowledge/items")
    assert collection_response.status_code == 200
    collection_data = collection_response.json()
    assert isinstance(collection_data.get("items"), list)
    assert isinstance(collection_data.get("summary"), dict)

    diagnostics_response = api_client.get(f"{api_base_url}/api/knowledge/diagnostics")
    assert diagnostics_response.status_code == 200
    diagnostics_data = diagnostics_response.json()
    assert isinstance(diagnostics_data.get("duplicates"), list)
    assert isinstance(diagnostics_data.get("conflicts"), list)
    assert isinstance(diagnostics_data.get("orphan_items"), list)

    suffix = uuid.uuid4().hex[:8]
    path_value = f"TEST/release-candidate/{suffix}"
    create_payload = {
        "path": path_value,
        "title": f"TEST Title {suffix}",
        "category": "company",
        "body": "TEST body for release candidate CRUD",
        "tags": ["TEST", "release"],
        "status": "active",
    }

    create_response = api_client.post(f"{api_base_url}/api/knowledge/items", json=create_payload)
    assert create_response.status_code == 200
    created = create_response.json()
    assert isinstance(created.get("path"), str)
    assert suffix in created.get("path")
    assert isinstance(created.get("title"), str)
    assert suffix in created.get("title")
    assert isinstance(created.get("item_id"), str)
    item_id = created["item_id"]

    get_response = api_client.get(f"{api_base_url}/api/knowledge/items/{item_id}")
    assert get_response.status_code == 200
    fetched = get_response.json()
    assert suffix in fetched.get("path", "")
    assert suffix in fetched.get("title", "")

    update_payload = {
        "path": path_value,
        "title": f"TEST Updated Title {suffix}",
        "category": "company",
        "body": "TEST updated body",
        "tags": ["TEST", "updated"],
        "status": "active",
    }
    update_response = api_client.put(f"{api_base_url}/api/knowledge/items/{item_id}", json=update_payload)
    assert update_response.status_code == 200
    updated = update_response.json()
    assert isinstance(updated.get("title"), str)
    assert suffix in updated.get("title")

    get_after_update = api_client.get(f"{api_base_url}/api/knowledge/items/{item_id}")
    assert get_after_update.status_code == 200
    persisted = get_after_update.json()
    assert suffix in persisted.get("title", "")

    archive_response = api_client.post(
        f"{api_base_url}/api/knowledge/items/{item_id}/archive",
        json={"status": "archived"},
    )
    assert archive_response.status_code == 200
    archived = archive_response.json()
    assert archived.get("status") == "archived"

    delete_response = api_client.delete(f"{api_base_url}/api/knowledge/items/{item_id}")
    assert delete_response.status_code == 200
    delete_data = delete_response.json()
    assert delete_data.get("deleted") is True

    get_after_delete = api_client.get(f"{api_base_url}/api/knowledge/items/{item_id}")
    assert get_after_delete.status_code == 404
