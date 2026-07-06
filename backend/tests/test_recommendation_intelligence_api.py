"""Recommendation intelligence package API tests and regression checks."""

import os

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


def _recommendation_payload(focus_area: str = "generate") -> dict:
    return {
        "objective": "رفع المبيعات بقرار تشغيلي موحد",
        "customer_description": "عميل B2B يحتاج خدمات تسويق رقمي وتفعيل محتوى",
        "sector": "التجزئة",
        "business_size": "متوسطة",
        "needs": ["تحسين التحويل", "زيادة الوعي"],
        "business_context": "منافسة مرتفعة وتذبذب في الطلب",
        "current_offer": "حزمة إدارة محتوى",
        "constraints": ["ميزانية محدودة", "موارد تنفيذ محدودة"],
        "focus_area": focus_area,
    }


# Recommendation package contract checks
@pytest.mark.parametrize(
    "endpoint,focus_area,expected_type",
    [
        ("/api/recommendations/generate", "generate", "generate"),
        ("/api/recommendations/services", "services", "services"),
        ("/api/recommendations/campaign", "campaign", "campaign"),
        ("/api/recommendations/pricing", "pricing", "pricing"),
        ("/api/recommendations/next-actions", "next_actions", "next_actions"),
    ],
)
def test_recommendation_endpoints_return_required_unified_fields(
    api_client: requests.Session,
    api_base_url: str,
    endpoint: str,
    focus_area: str,
    expected_type: str,
):
    response = api_client.post(f"{api_base_url}{endpoint}", json=_recommendation_payload(focus_area=focus_area))
    assert response.status_code == 200

    data = response.json()
    assert data["recommendation_type"] == expected_type
    assert isinstance(data["recommended_services"], list)
    assert isinstance(data["recommended_campaign"], list)
    assert isinstance(data["recommended_pricing_strategy"], list)
    assert isinstance(data["recommended_communication_style"], list)
    assert isinstance(data["recommended_next_actions"], list)
    assert isinstance(data["priority_score"], (int, float))
    assert isinstance(data["confidence_score"], (int, float))
    assert 0 <= float(data["priority_score"]) <= 100
    assert 0 <= float(data["confidence_score"]) <= 100
    assert isinstance(data["evidence"], list)
    assert isinstance(data["alternatives"], list)


# Regression checks for existing capability packages
def test_customer_analyze_regression_after_recommendation_integration(api_client: requests.Session, api_base_url: str):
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


def test_market_analyze_regression_after_recommendation_integration(api_client: requests.Session, api_base_url: str):
    payload = {
        "objective": "تحليل السوق لاختيار أفضل قرار نمو",
        "sector": "المطاعم والكافيهات",
        "focus_area": "market",
        "business_context": "شركة متوسطة تريد التوسع في موسم قادم",
        "current_offer": "باقة هوية ومطبوعات",
        "constraints": ["ميزانية محدودة", "موعد تنفيذ قصير"],
    }
    response = api_client.post(f"{api_base_url}/api/market/analyze", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["analysis_type"] == "market"
    assert isinstance(data["confidence_score"], (int, float))
    assert 0 <= float(data["confidence_score"]) <= 100
    assert isinstance(data["recommended_decision"], str)
    assert data["recommended_decision"].strip() != ""