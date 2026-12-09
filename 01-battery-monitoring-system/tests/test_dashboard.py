import pytest
from dashboard.app import app
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BMS_DB_PATH", str(tmp_path / "telemetry.sqlite3"))
    return TestClient(app)


def test_index_is_the_instrument_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Pack monitor" in response.text
    assert 'id="c-v"' in response.text


def test_empty_history(client):
    response = client.get("/api/telemetry")
    assert response.status_code == 200
    assert response.json() == {"count": 0, "samples": []}


def test_post_then_get_roundtrip(client):
    payload = {
        "pack_v": 7.62,
        "cells": [3.81, 3.81],
        "current_a": 0.42,
        "temp_c": 31.5,
        "soc": 64.0,
        "faults": [],
        "warnings": ["IMBALANCE"],
        "cutoff": False,
        "device_ms": 1500,
    }
    posted = client.post("/api/telemetry", json=payload)
    assert posted.status_code == 200
    assert posted.json()["ok"] is True

    body = client.get("/api/telemetry").json()
    assert body["count"] == 1
    sample = body["samples"][0]
    assert sample["pack_v"] == pytest.approx(7.62)
    assert sample["cells"] == [3.81, 3.81]
    assert sample["warnings"] == ["IMBALANCE"]
    assert sample["cutoff"] is False
    assert sample["device_ms"] == 1500


def test_cutoff_sample_is_stored(client):
    payload = {
        "pack_v": 8.50,
        "cells": [4.25, 4.25],
        "current_a": 0.1,
        "temp_c": 28.0,
        "soc": None,
        "faults": ["OV"],
        "warnings": [],
        "cutoff": True,
    }
    assert client.post("/api/telemetry", json=payload).status_code == 200
    sample = client.get("/api/telemetry").json()["samples"][0]
    assert sample["faults"] == ["OV"]
    assert sample["soc"] is None
    assert sample["cutoff"] is True


def test_rejects_empty_cell_list(client):
    payload = {
        "pack_v": 0.0,
        "cells": [],
        "cutoff": True,
    }
    assert client.post("/api/telemetry", json=payload).status_code == 422
