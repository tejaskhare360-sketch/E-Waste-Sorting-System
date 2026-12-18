from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from edge.agent.config import ConfigStore
from edge.agent.main import create_app
from edge.agent.runtime import EdgeAgent


class FakePrediction:
    def __init__(self, *, uncertain: bool = True) -> None:
        self.category = "Others" if uncertain else "PCBs"
        self.candidate_category = "Wires" if uncertain else "PCBs"
        self.confidence = 0.42 if uncertain else 0.94
        self.confidence_threshold = 0.75
        self.accepted = not uncertain
        self.needs_review = uncertain

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "candidate_category": self.candidate_category,
            "confidence": self.confidence,
            "confidence_threshold": self.confidence_threshold,
            "accepted": self.accepted,
            "needs_review": self.needs_review,
            "confidence_scores": {"PCBs": 0.2, "Wires": self.confidence},
        }


class FakeCamera:
    instances: list["FakeCamera"] = []

    def __init__(self, url: str, **_kwargs) -> None:
        self.url = url
        self.closed = threading.Event()
        self.instances.append(self)

    def capture(self):
        if "fail" in self.url:
            raise OSError("synthetic camera connection failure")
        return np.zeros((120, 160, 3), dtype=np.uint8)

    def frames(self):
        while not self.closed.is_set():
            yield self.capture()
            time.sleep(0.02)

    def close(self) -> None:
        self.closed.set()


@pytest.fixture
def agent_fixture(tmp_path: Path):
    FakeCamera.instances.clear()
    submitted_records: list[tuple[str, dict]] = []

    def model_loader(_model_path: Path):
        return object(), {"image_size": [32, 32], "confidence_threshold": 0.75}

    def predictor(_model, _frame, **_kwargs):
        return FakePrediction(uncertain=True)

    async def backend_sender(url: str, record: dict):
        submitted_records.append((url, record))
        return {"item_id": record["item_id"], "sorting_status": record["sorting_status"]}

    agent = EdgeAgent(
        config_store=ConfigStore(tmp_path / "agent-config.json"),
        model_path=tmp_path / "model.keras",
        camera_factory=FakeCamera,
        model_loader=model_loader,
        predictor=predictor,
        backend_sender=backend_sender,
        backend_url="http://127.0.0.1:8000",
        prediction_interval=0.05,
        controller_poll_interval=0.05,
        simulation_mode=True,
    )
    app = create_app(agent)
    return app, agent, submitted_records


@pytest.fixture
def local_client(agent_fixture):
    app, _agent, _records = agent_fixture
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client


def wait_for_prediction(client: TestClient, timeout: float = 2.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        prediction = client.get("/api/status").json()["ai"]["prediction"]
        if prediction is not None:
            return prediction
        time.sleep(0.02)
    raise AssertionError("AI did not publish a test prediction")
