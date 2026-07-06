"""Market intelligence package API tests and customer analyze regression."""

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


@pytest.mark.parametrize(
    "endpoint,expected_analysis_type",
    [
        ("/api/market/analyze", "market"),
        ("/api/market/opportunities", "opportunities"),
        ("/api/market/competitors", "competitors"),
        ("/api/market/seasonality", "seasonality"),
        ("/api/market/pricing", "pricing"),
    ],
)
def test_market_endpoints_return_required_decision_fields(
    api_client: requests.Session,
    api_base_url: str,
    endpoint: str,
    expected_analysis_type: str,
):
    # Market capability package endpoints contract validation
    payload = {
        "objective": "تحليل السوق لاختيار أفضل قرار نمو", 
        "sector": "المطاعم والكافيهات",
        "focus_area": "market",
        "business_context": "شركة متوسطة تريد التوسع في موسم قادم",
        "current_offer": "باقة هوية ومطبوعات",
        "constraints": ["ميزانية محدودة", "موعد تنفيذ قصير"],
    }

    response = api_client.post(f"{api_base_url}{endpoint}", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["analysis_type"] == expected_analysis_type
    assert isinstance(data["confidence_score"], (int, float))
    assert 0 <= float(data["confidence_score"]) <= 100
    assert isinstance(data["recommended_decision"], str)
    assert data["recommended_decision"].strip() != ""
    assert isinstance(data["alternatives"], list)
    assert isinstance(data["evidence_used"], list)


def test_customer_analyze_regression_after_market_integration(api_client: requests.Session, api_base_url: str):
    # Regression for existing customer package after market integration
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
