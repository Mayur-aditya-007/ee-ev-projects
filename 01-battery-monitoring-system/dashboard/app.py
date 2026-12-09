"""Store pack telemetry and serve a single-page chart.

The ESP32 posts JSON here. Nothing in this process invents samples: the page
stays empty until a device (or a test) writes a row.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_DB = Path(__file__).resolve().parent / "bms_telemetry.sqlite3"

app = FastAPI(title="Pack monitor dashboard", version="0.1.0")


class TelemetryIn(BaseModel):
    pack_v: float
    cells: list[float] = Field(min_length=1, max_length=4)
    current_a: float | None = None
    temp_c: float | None = None
    soc: float | None = None
    faults: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    cutoff: bool
    device_ms: int | None = None


def db_path() -> Path:
    override = os.environ.get("BMS_DB_PATH")
    return Path(override) if override else DEFAULT_DB


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            received_at TEXT NOT NULL,
            device_ms INTEGER,
            pack_v REAL NOT NULL,
            cells_json TEXT NOT NULL,
            current_a REAL,
            temp_c REAL,
            soc REAL,
            faults_json TEXT NOT NULL,
            warnings_json TEXT NOT NULL,
            cutoff INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "received_at": row["received_at"],
        "device_ms": row["device_ms"],
        "pack_v": row["pack_v"],
        "cells": json.loads(row["cells_json"]),
        "current_a": row["current_a"],
        "temp_c": row["temp_c"],
        "soc": row["soc"],
        "faults": json.loads(row["faults_json"]),
        "warnings": json.loads(row["warnings_json"]),
        "cutoff": bool(row["cutoff"]),
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/telemetry")
def post_telemetry(sample: TelemetryIn) -> dict:
    received = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO samples (
                received_at, device_ms, pack_v, cells_json, current_a, temp_c,
                soc, faults_json, warnings_json, cutoff
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                received,
                sample.device_ms,
                sample.pack_v,
                json.dumps(sample.cells),
                sample.current_a,
                sample.temp_c,
                sample.soc,
                json.dumps(sample.faults),
                json.dumps(sample.warnings),
                1 if sample.cutoff else 0,
            ),
        )
        new_id = cur.lastrowid
    return {"ok": True, "id": new_id}


@app.get("/api/telemetry")
def get_telemetry(limit: int = Query(default=300, ge=1, le=2000)) -> dict:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM samples ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    # Oldest first so charts scroll left to right.
    samples = [_row_to_dict(row) for row in reversed(rows)]
    return {"count": len(samples), "samples": samples}
