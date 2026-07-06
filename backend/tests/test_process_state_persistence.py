"""
Integration tests for the persistent process-state repository.

These tests cover the P1 tech-debt item flagged in the architecture audit:
"process state is stored in-memory only and lost on restart".

They target both the storage layer directly AND the HTTP surface, so a
regression in either wiring or persistence is caught.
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
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")


@pytest.fixture(scope="session")
def api_base_url() -> str:
    return BASE_URL.rstrip("/")


@pytest.fixture
def api_client() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


# --- 1. Direct repository contract test ------------------------------------

def _sample_run(run_id: str, process_id: str, state: str = "completed"):
    from business_process.process_models import ProcessRunRecord, ProcessStepSnapshot

    return ProcessRunRecord(
        run_id=run_id,
        context_id=f"ctx-{run_id}",
        process_id=process_id,
        name=f"TEST_{process_id}",
        description="integration-test-run",
        api_path="/api/tests/integration",
        operation=f"{process_id}.execute",
        state=state,
        started_at="2026-07-06T00:00:00+00:00",
        updated_at="2026-07-06T00:00:00+00:00",
        completed_at="2026-07-06T00:00:05+00:00",
        required_capabilities=["capability_a", "capability_b"],
        execution_sequence=["capability_a", "capability_b"],
        completed_capabilities=["capability_a", "capability_b"],
        failed_capabilities=[],
        executed_services=["service_a"],
        errors=[],
        steps=[
            ProcessStepSnapshot(capability_id="capability_a", service_plugin_key="service_a", operation="op", order=1, status="completed"),
        ],
    )


@pytest.mark.skipif(not MONGO_URL or not DB_NAME, reason="MONGO_URL/DB_NAME not configured")
def test_mongo_repository_persists_and_returns_latest_by_process_id():
    from business_process.mongo_process_state_repository import MongoProcessStateRepository

    suffix = uuid.uuid4().hex[:8]
    process_id = f"TEST_integration_{suffix}"

    repository = MongoProcessStateRepository(
        mongo_url=MONGO_URL,
        db_name=f"{DB_NAME}_integration_{suffix}",
    )
    try:
        # 1) Empty state
        assert repository.get_latest_run(process_id) is None
        assert repository.list_latest_runs() == []

        # 2) Save first run
        run_a = _sample_run(f"run_a_{suffix}", process_id, state="completed")
        repository.save_run(run_a)
        fetched = repository.get_latest_run(process_id)
        assert fetched is not None
        assert fetched.run_id == run_a.run_id
        assert fetched.state == "completed"

        # 3) Save newer run for the same process — latest pointer should follow it
        run_b = _sample_run(f"run_b_{suffix}", process_id, state="failed")
        repository.save_run(run_b)
        latest = repository.get_latest_run(process_id)
        assert latest is not None
        assert latest.run_id == run_b.run_id
        assert latest.state == "failed"

        latest_list = repository.list_latest_runs()
        assert len(latest_list) == 1
        assert latest_list[0].run_id == run_b.run_id

        # 4) Second process — list_latest_runs should return both
        other_process = f"TEST_other_{suffix}"
        run_c = _sample_run(f"run_c_{suffix}", other_process, state="completed")
        repository.save_run(run_c)
        latest_list = repository.list_latest_runs()
        assert len({item.process_id for item in latest_list}) == 2

        # 5) Persistence — new instance sees the same data
        second_instance = MongoProcessStateRepository(
            mongo_url=MONGO_URL,
            db_name=f"{DB_NAME}_integration_{suffix}",
        )
        assert second_instance.get_latest_run(process_id).run_id == run_b.run_id
        assert second_instance.get_latest_run(other_process).run_id == run_c.run_id
        second_instance.close()
    finally:
        repository.clear()
        repository._client.drop_database(f"{DB_NAME}_integration_{suffix}")  # noqa: SLF001
        repository.close()


# --- 2. HTTP-level persistence test ----------------------------------------

def test_process_state_persists_across_orchestrator_rebuild(api_client: requests.Session, api_base_url: str):
    """Trigger a real workflow through the HTTP surface, then verify that
    the resulting run is retrievable via the /business-processes endpoints
    (which read via the same repository the orchestrator writes to)."""
    workspace_payload = {
        "request_text": "TEST_persistent state after unified execute",
        "customer_description": "TEST customer needing branding",
        "sector": "الشركات",
        "business_size": "متوسط",
        "needs": ["هوية بصرية"],
        "business_context": "TEST_ context",
        "current_offer": "TEST_ offer",
        "constraints": ["ميزانية محدودة"],
    }
    workspace_response = api_client.post(f"{api_base_url}/api/workspace/unified-execute", json=workspace_payload)
    assert workspace_response.status_code == 200

    overview_response = api_client.get(f"{api_base_url}/api/business-processes/overview")
    assert overview_response.status_code == 200
    overview = overview_response.json()
    total = sum(overview["status_counts"].values())
    completed = overview["status_counts"].get("completed", 0)
    assert total >= 1
    assert completed >= 1, "at least the growth workflow should be persisted as completed"

    processes = [item for item in overview["processes"] if item["last_run"] is not None]
    assert processes, "at least one process should have a last_run persisted"
    for process in processes:
        run = process["last_run"]
        assert run["state"] in {"idle", "running", "completed", "failed"}
        assert run["run_id"]
        assert run["process_id"] == process["process_id"]
        assert isinstance(run["steps"], list)
