from abc import ABC, abstractmethod
from typing import Dict, List

from .process_models import ProcessRunRecord


class ProcessStateRepository(ABC):
    @abstractmethod
    def save_run(self, record: ProcessRunRecord) -> ProcessRunRecord:
        raise NotImplementedError

    @abstractmethod
    def get_latest_run(self, process_id: str) -> ProcessRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def list_latest_runs(self) -> List[ProcessRunRecord]:
        raise NotImplementedError


class InMemoryProcessStateRepository(ProcessStateRepository):
    def __init__(self):
        self._runs_by_id: Dict[str, ProcessRunRecord] = {}
        self._latest_run_by_process: Dict[str, str] = {}

    def save_run(self, record: ProcessRunRecord) -> ProcessRunRecord:
        self._runs_by_id[record.run_id] = record
        self._latest_run_by_process[record.process_id] = record.run_id
        return record

    def get_latest_run(self, process_id: str) -> ProcessRunRecord | None:
        run_id = self._latest_run_by_process.get(process_id)
        if not run_id:
            return None
        return self._runs_by_id.get(run_id)

    def list_latest_runs(self) -> List[ProcessRunRecord]:
        return [
            self._runs_by_id[run_id]
            for run_id in self._latest_run_by_process.values()
            if run_id in self._runs_by_id
        ]