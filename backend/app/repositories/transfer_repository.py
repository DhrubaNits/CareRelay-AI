import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TransferRepository:
    """Local persistence for synthetic sessions and shared synthetic capacity."""

    def __init__(self, database_path: Path, hospital_data_path: Path) -> None:
        self.database_path = database_path
        self.hospital_data_path = hospital_data_path
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def connection(self):
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS synthetic_capacity (
                    hospital_id TEXT NOT NULL,
                    bed_type TEXT NOT NULL,
                    available_beds INTEGER NOT NULL CHECK(available_beds >= 0),
                    PRIMARY KEY (hospital_id, bed_type)
                );
                CREATE TABLE IF NOT EXISTS transfer_sessions (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    current_hospital_id TEXT NOT NULL,
                    recommended_hospital_id TEXT,
                    request_json TEXT NOT NULL,
                    recommendation_json TEXT NOT NULL,
                    selected_hospital_id TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    approved_at TEXT,
                    reserved_at TEXT,
                    reservation_reference TEXT,
                    notification_status TEXT
                );
                CREATE TABLE IF NOT EXISTS transfer_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transfer_session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(transfer_session_id) REFERENCES transfer_sessions(id)
                );
                CREATE TABLE IF NOT EXISTS reservation_sequence (id INTEGER PRIMARY KEY CHECK(id = 1), value INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_runs (
                    agent_run_id TEXT PRIMARY KEY,
                    transfer_session_id TEXT NOT NULL,
                    coordination_mode TEXT NOT NULL,
                    recommended_hospital_id TEXT,
                    rationale TEXT NOT NULL,
                    tool_calls_completed INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(transfer_session_id) REFERENCES transfer_sessions(id)
                );
            """)
            if connection.execute("SELECT COUNT(*) FROM synthetic_capacity").fetchone()[0] == 0:
                self._restore_capacity(connection)
            connection.execute("INSERT OR IGNORE INTO reservation_sequence(id, value) VALUES(1, 0)")

    def _restore_capacity(self, connection: sqlite3.Connection) -> None:
        hospitals = json.loads(self.hospital_data_path.read_text(encoding="utf-8"))
        for hospital in hospitals:
            for bed_type, beds in hospital["bed_availability"].items():
                connection.execute("INSERT INTO synthetic_capacity VALUES (?, ?, ?)", (hospital["id"], bed_type, beds))

    def capacities_for(self, hospital_id: str) -> dict[str, int]:
        with self.connection() as connection:
            return {row["bed_type"]: row["available_beds"] for row in connection.execute("SELECT bed_type, available_beds FROM synthetic_capacity WHERE hospital_id = ?", (hospital_id,))}

    def create_session(self, request: dict, recommendation: dict) -> str:
        session_id, now = str(uuid4()), utc_now()
        with self.connection() as connection:
            connection.execute("""INSERT INTO transfer_sessions VALUES (?, ?, ?, ?, ?, ?, NULL, 'recommendation_ready', ?, ?, NULL, NULL, NULL, NULL)""", (session_id, request["caseId"], request["currentHospitalId"], (recommendation.get("recommendedHospital") or {}).get("hospitalId"), json.dumps(request), json.dumps(recommendation), now, now))
            self.add_event(connection, session_id, "transfer_request_validated", "Transfer request validated", "deterministic-engine", now)
            self.add_event(connection, session_id, "mcp_evidence_collected", "MCP hospital evidence collected", "MCP", now)
            self.add_event(connection, session_id, "hospitals_ranked", "Hospitals ranked deterministically", "deterministic-engine", now)
            self.add_event(connection, session_id, "human_review_requested", "Human review requested", "human-review", now)
        return session_id

    def add_event(self, connection: sqlite3.Connection, session_id: str, event_type: str, message: str, source: str, timestamp: str | None = None) -> None:
        connection.execute("INSERT INTO transfer_events(transfer_session_id,event_type,message,source,created_at) VALUES (?, ?, ?, ?, ?)", (session_id, event_type, message, source, timestamp or utc_now()))

    def record_agent_run(self, session_id: str, agent_run_id: str, coordination_mode: str,
                         recommended_hospital_id: str | None, rationale: str,
                         tool_calls_completed: int) -> None:
        now = utc_now()
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                (agent_run_id, session_id, coordination_mode, recommended_hospital_id,
                 rationale, tool_calls_completed, now),
            )
            self.add_event(connection, session_id, "agent_coordination_completed",
                           "Recommendation prepared for human review", "coordination", now)

    def get_session(self, session_id: str) -> dict | None:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM transfer_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row: return None
            return self._session_dict(connection, row)

    def _session_dict(self, connection: sqlite3.Connection, row: sqlite3.Row) -> dict:
        data = dict(row)
        data["request"] = json.loads(data.pop("request_json"))
        data["recommendation"] = json.loads(data.pop("recommendation_json"))
        data["events"] = [dict(event) for event in connection.execute("SELECT event_type, message, source, created_at FROM transfer_events WHERE transfer_session_id = ? ORDER BY id", (row["id"],))]
        return data

    def approve(self, session_id: str, selected_hospital_id: str) -> dict:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM transfer_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row: raise KeyError(session_id)
            if row["status"] in {"approved", "reserved", "handoff_ready", "notified"}:
                if row["selected_hospital_id"] == selected_hospital_id: return self._session_dict(connection, row)
                raise ValueError("This transfer session has already been approved for a different hospital.")
            if row["status"] != "recommendation_ready": raise ValueError(f"Cannot approve a transfer in '{row['status']}' status.")
            now = utc_now()
            connection.execute("UPDATE transfer_sessions SET selected_hospital_id=?, status='approved', approved_at=?, updated_at=? WHERE id=?", (selected_hospital_id, now, now, session_id))
            self.add_event(connection, session_id, "recommendation_approved", "Recommendation approved by human review", "human-review", now)
            return self._session_dict(connection, connection.execute("SELECT * FROM transfer_sessions WHERE id=?", (session_id,)).fetchone())

    def reserve(self, session_id: str, hospital_id: str, bed_type: str) -> tuple[dict, bool]:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM transfer_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row: raise KeyError(session_id)
            if row["status"] in {"reserved", "handoff_ready", "notified"}: return self._session_dict(connection, row), True
            if row["status"] != "approved": raise ValueError("A simulated reservation is permitted only after human approval.")
            now = utc_now()
            self.add_event(connection, session_id, "capacity_rechecked", "Capacity rechecked through MCP", "MCP", now)
            updated = connection.execute("UPDATE synthetic_capacity SET available_beds=available_beds-1 WHERE hospital_id=? AND bed_type=? AND available_beds > 0", (hospital_id, bed_type)).rowcount
            if not updated:
                connection.execute("UPDATE transfer_sessions SET status='reservation_failed', updated_at=? WHERE id=?", (now, session_id))
                self.add_event(connection, session_id, "reservation_failed", "Simulated reservation failed: required capacity unavailable", "simulation", now)
                return self._session_dict(connection, connection.execute("SELECT * FROM transfer_sessions WHERE id=?", (session_id,)).fetchone()), False
            reference = f"CR-RES-{connection.execute('UPDATE reservation_sequence SET value=value+1 WHERE id=1 RETURNING value').fetchone()[0]:06d}"
            connection.execute("UPDATE transfer_sessions SET status='reserved', reserved_at=?, reservation_reference=?, updated_at=? WHERE id=?", (now, reference, now, session_id))
            self.add_event(connection, session_id, "bed_reserved", f"Simulated bed reserved ({reference})", "simulation", now)
            self.add_event(connection, session_id, "handoff_generated", "Structured operational handoff generated", "deterministic-engine", now)
            return self._session_dict(connection, connection.execute("SELECT * FROM transfer_sessions WHERE id=?", (session_id,)).fetchone()), False

    def notify(self, session_id: str) -> tuple[dict, bool]:
        with self.connection() as connection:
            row = connection.execute("SELECT * FROM transfer_sessions WHERE id=?", (session_id,)).fetchone()
            if not row: raise KeyError(session_id)
            if row["status"] == "notified": return self._session_dict(connection, row), True
            if row["status"] not in {"reserved", "handoff_ready"}: raise ValueError("A simulated notification is permitted only after a successful simulated reservation.")
            now = utc_now()
            connection.execute("UPDATE transfer_sessions SET status='notified', notification_status='simulated-delivered', updated_at=? WHERE id=?", (now, session_id))
            self.add_event(connection, session_id, "notification_delivered", "Simulated notification delivered; no real hospital was contacted", "simulation", now)
            return self._session_dict(connection, connection.execute("SELECT * FROM transfer_sessions WHERE id=?", (session_id,)).fetchone()), False

    def reset_demo(self) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM agent_runs")
            connection.execute("DELETE FROM transfer_events")
            connection.execute("DELETE FROM transfer_sessions")
            connection.execute("DELETE FROM synthetic_capacity")
            self._restore_capacity(connection)
            connection.execute("UPDATE reservation_sequence SET value=0 WHERE id=1")
