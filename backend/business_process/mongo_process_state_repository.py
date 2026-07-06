"""
Persistent MongoDB-backed implementation of :class:`ProcessStateRepository`.

Design notes
------------
* Keeps the exact same public contract (`save_run` / `get_latest_run` /
  `list_latest_runs`) as :class:`InMemoryProcessStateRepository` so that
  every call site continues to work unchanged.
* Uses two collections:
    ``process_runs``          – full history of :class:`ProcessRunRecord`
                                documents keyed by ``run_id``.
    ``process_latest_runs``   – tiny index keyed by ``process_id`` that
                                stores the ``run_id`` of the latest run.
  Splitting the state this way keeps the "latest run" lookup O(1) and
  preserves the full audit trail as a side effect.
* Persists Pydantic models via ``model_dump(mode="json")`` so nested
  datetimes / enums round-trip safely, and rehydrates via
  ``ProcessRunRecord.model_validate(...)``.
* Never returns the raw Mongo ``_id`` — it is projected out of every read.
"""

from __future__ import annotations

from typing import Any, Dict, List

from pymongo import ASCENDING, MongoClient
from pymongo.collection import Collection

from .process_models import ProcessRunRecord
from .process_state_repository import ProcessStateRepository


class MongoProcessStateRepository(ProcessStateRepository):
    """
    MongoDB-backed process state repository.

    Args:
        mongo_url: standard Mongo connection URI.
        db_name:   target database (should match ``DB_NAME`` env var).
        runs_collection: collection name for the full ``ProcessRunRecord``
            history. Defaults to ``process_runs``.
        latest_collection: collection name for the small ``process_id → run_id``
            latest-run index. Defaults to ``process_latest_runs``.
    """

    def __init__(
        self,
        mongo_url: str,
        db_name: str,
        *,
        runs_collection: str = "process_runs",
        latest_collection: str = "process_latest_runs",
        server_selection_timeout_ms: int = 3000,
    ) -> None:
        self._client: MongoClient = MongoClient(
            mongo_url,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
        )
        self._db = self._client[db_name]
        self._runs: Collection = self._db[runs_collection]
        self._latest: Collection = self._db[latest_collection]
        self._ensure_indexes()

    def _ensure_indexes(self) -> None:
        # Unique index on run_id — every persisted run is addressable.
        self._runs.create_index([("run_id", ASCENDING)], unique=True, name="uniq_run_id")
        # Unique index on process_id in the latest-run map.
        self._latest.create_index([("process_id", ASCENDING)], unique=True, name="uniq_process_id")

    def save_run(self, record: ProcessRunRecord) -> ProcessRunRecord:
        document: Dict[str, Any] = record.model_dump(mode="json")
        self._runs.replace_one({"run_id": record.run_id}, document, upsert=True)
        self._latest.replace_one(
            {"process_id": record.process_id},
            {"process_id": record.process_id, "run_id": record.run_id},
            upsert=True,
        )
        return record

    def get_latest_run(self, process_id: str) -> ProcessRunRecord | None:
        pointer = self._latest.find_one({"process_id": process_id}, {"_id": 0, "run_id": 1})
        if not pointer:
            return None
        run_document = self._runs.find_one({"run_id": pointer["run_id"]}, {"_id": 0})
        if not run_document:
            return None
        return ProcessRunRecord.model_validate(run_document)

    def list_latest_runs(self) -> List[ProcessRunRecord]:
        pointers = list(self._latest.find({}, {"_id": 0, "run_id": 1}))
        run_ids = [pointer["run_id"] for pointer in pointers if pointer.get("run_id")]
        if not run_ids:
            return []
        run_documents = self._runs.find({"run_id": {"$in": run_ids}}, {"_id": 0})
        return [ProcessRunRecord.model_validate(document) for document in run_documents]

    # Diagnostic helpers -----------------------------------------------------
    # Not part of the ProcessStateRepository contract, but useful for
    # operational tooling (imports elsewhere are explicit).

    def clear(self) -> None:
        """Remove every stored run. Intended for tests / factory resets."""
        self._runs.delete_many({})
        self._latest.delete_many({})

    def close(self) -> None:
        self._client.close()
