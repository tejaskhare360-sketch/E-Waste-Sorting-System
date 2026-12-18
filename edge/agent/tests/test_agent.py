from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edge.agent.config import ConfigStore, validate_camera_url
from edge.agent.runtime import EdgeAgent
from edge.agent.tests.conftest import wait_for_prediction


def test_camera_url_validation_and_atomic_config_save(tmp_path: Path):
    config_path = tmp_path / "nested" / "config.json"
    store = ConfigStore(config_path)
    saved = store.save_camera_url("  http://192.168.1.40:8080/video  ")

    assert saved.camera_url == "http://192.168.1.40:8080/video"
    assert store.load().camera_url == saved.camera_url
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "camera_url": "http://192.168.1.40:8080/video"
    }

    for invalid in ("", "rtsp://192.168.1.40/video", "http://user:pass@phone/video"):
        with pytest.raises(ValueError):
            validate_camera_url(invalid)


def test_camera_test_connect_persists_url_and_disconnect(local_client, agent_fixture):
    _app, agent, _records = agent_fixture
    tested = local_client.post(
        "/api/camera/test",
        json={"url": "http://192.168.1.40:8080/video", "timeout_seconds": 2},
    )
    assert tested.status_code == 200
    assert tested.json()["connected"] is True
    assert tested.json()["width"] == 160

    connected = local_client.post(
        "/api/camera/connect", json={"url": "http://192.168.1.41:8080/video"}
    )
    assert connected.status_code == 200
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        status = local_client.get("/api/status").json()
        if status["camera"]["connected"]:
            break
        time.sleep(0.02)
    assert status["camera"]["url"] == "http://192.168.1.41:8080/video"
    assert agent.config_store.load().camera_url == status["camera"]["url"]

    disconnected = local_client.post("/api/camera/disconnect")
    assert disconnected.status_code == 200
    assert local_client.get("/api/status").json()["camera"]["status"] == "DISCONNECTED"


def test_live_video_is_mjpeg(local_client):
    assert local_client.post(
        "/api/camera/connect", json={"url": "http://192.168.1.40:8080/video"}
    ).status_code == 200
    with local_client.stream("GET", "/api/video") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(
            "multipart/x-mixed-replace; boundary=frame"
        )
        first_chunk = next(response.iter_bytes())
        assert b"--frame" in first_chunk
        assert b"Content-Type: image/jpeg" in first_chunk


def test_simulation_and_esp32_status_are_read_only(local_client):
    status = local_client.get("/api/status").json()
    assert status["machine"]["mode"] == "simulation"
    assert status["machine"]["motion_enabled"] is False
    assert status["esp32"]["connected"] is True
    assert "SIMULATION" in status["esp32"]["status"]

    missing_motion_api = local_client.post("/api/conveyor/start")
    assert missing_motion_api.status_code == 404

    changed = local_client.post(
        "/api/controller/connect", json={"mode": "simulation"}
    )
    assert changed.status_code == 200
    assert changed.json()["mode"] == "simulation"


def test_uncertain_prediction_stays_in_review_until_operator_submits(
    local_client, agent_fixture
):
    _app, _agent, submitted_records = agent_fixture
    local_client.post(
        "/api/camera/connect", json={"url": "http://192.168.1.40:8080/video"}
    )
    prediction = wait_for_prediction(local_client)
    assert prediction["category"] == "Others"
    assert prediction["candidate_category"] == "Wires"
    assert prediction["needs_review"] is True
    assert submitted_records == []

    invalid_success = local_client.post(
        "/api/records",
        json={
            "category": "PCBs",
            "sorting_status": "success",
            "manual_reviewed": False,
            "sorting_completed": False,
        },
    )
    assert invalid_success.status_code == 422
    assert submitted_records == []

    pending_review = local_client.post(
        "/api/records",
        json={"category": "Others", "sorting_status": "needs_review"},
    )
    assert pending_review.status_code == 201
    assert pending_review.json()["record"]["category"] == "Others"
    assert submitted_records[-1][1]["sorting_status"] == "needs_review"

    unreviewed_override = local_client.post(
        "/api/records",
        json={"category": "Wires", "sorting_status": "needs_review"},
    )
    assert unreviewed_override.status_code == 422
    assert len(submitted_records) == 1

    manually_completed = local_client.post(
        "/api/records",
        json={
            "category": "PCBs",
            "sorting_status": "success",
            "manual_reviewed": True,
            "sorting_completed": True,
        },
    )
    assert manually_completed.status_code == 201
    assert submitted_records[-1][1]["category"] == "PCBs"
    assert submitted_records[-1][1]["sorting_status"] == "success"
    assert submitted_records[-1][1]["ai_confidence"] == 0.2


def test_cross_origin_requests_are_rejected(local_client):
    response = local_client.post(
        "/api/camera/connect",
        headers={"origin": "http://attacker.example"},
        json={"url": "http://192.168.1.40:8080/video"},
    )
    assert response.status_code == 403
    assert local_client.get(
        "/api/health", headers={"host": "192.168.1.40:8765"}
    ).status_code == 403


def test_camera_test_failure_does_not_disconnect_active_stream(local_client):
    local_client.post(
        "/api/camera/connect", json={"url": "http://192.168.1.40:8080/video"}
    )
    response = local_client.post(
        "/api/camera/test",
        json={"url": "http://fail.test:8080/video", "timeout_seconds": 1},
    )
    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert local_client.get("/api/status").json()["camera"]["url"] == (
        "http://192.168.1.40:8080/video"
    )


def test_missing_model_does_not_prevent_simulation(tmp_path: Path):
    def unavailable(_path):
        raise FileNotFoundError("model weights are not installed")

    agent = EdgeAgent(
        config_store=ConfigStore(tmp_path / "config.json"),
        model_path=tmp_path / "missing.keras",
        model_loader=unavailable,
        simulation_mode=True,
        controller_poll_interval=0.05,
    )
    from fastapi import FastAPI
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        agent.start()
        try:
            yield
        finally:
            agent.stop()

    app = FastAPI(lifespan=lifespan)
    app.state.agent = agent
    from edge.agent.main import LoopbackOnlyMiddleware

    app.add_middleware(LoopbackOnlyMiddleware)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        status = agent.get_status()
        assert status["ai"]["available"] is False
        assert status["ai"]["status"] == "UNAVAILABLE"
        assert status["esp32"]["status"] == "SIMULATION (NO HARDWARE)"
