import csv
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DB_PATH = BASE_DIR / "sahulat_concierge.db"
TRACE_LOG_PATH = LOG_DIR / "trace_events.jsonl"


def mask_pii(text: str) -> str:
    """Redact emails, Pakistani phone numbers, and CNIC-like patterns before logging."""
    if not text:
        return ""
    # Mask emails
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", text)
    # Mask phone numbers (+92 / 03xx / 10-13 digit sequences)
    text = re.sub(r"(\+92|0092|0)?3\d{2}[-\s]?\d{7}", "[REDACTED_PHONE]", text)
    text = re.sub(r"\b\d{5}-\d{7}-\d\b", "[REDACTED_CNIC]", text)
    return text


def sanitize_payload(data: Any) -> Any:
    """Recursively mask PII keys and values in dicts/lists/strings."""
    pii_keys = {"phone", "email", "cnic", "address", "password", "api_key"}
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            if str(k).lower() in pii_keys:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_payload(v)
        return cleaned
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    if isinstance(data, str):
        return mask_pii(data)
    return data


class SahulatStorage:
    """Persistent SQLite storage for bookings, session memory, and PII-safe trace logs."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._seed_bookings_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bookings (
                    booking_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    service_id TEXT NOT NULL,
                    service_name TEXT DEFAULT '',
                    provider_name TEXT DEFAULT '',
                    area TEXT NOT NULL,
                    booked_at TEXT NOT NULL,
                    scheduled_for TEXT NOT NULL,
                    slot TEXT DEFAULT '10:00',
                    status TEXT NOT NULL,
                    quoted_price_pkr INTEGER NOT NULL,
                    channel TEXT DEFAULT 'AI Concierge'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS session_memory (
                    session_id TEXT PRIMARY KEY,
                    customer_id TEXT DEFAULT 'C00001',
                    area TEXT DEFAULT '',
                    preferred_language TEXT DEFAULT 'English',
                    session_spend_pkr INTEGER DEFAULT 0,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    details_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _seed_bookings_if_empty(self) -> None:
        seed_csv = DATA_DIR / "bookings.csv"
        if not seed_csv.exists():
            return
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
            if count > 0:
                return
            rows_to_insert = []
            with open(seed_csv, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for idx, row in enumerate(reader):
                    if idx >= 150:  # Keep startup fast while preserving realistic history
                        break
                    rows_to_insert.append(
                        (
                            row.get("booking_id", f"B{idx+1:06d}"),
                            row.get("customer_id", "C00001"),
                            row.get("provider_id", "P0001"),
                            row.get("service_id", "S001"),
                            "",
                            "",
                            row.get("area", "DHA"),
                            row.get("booked_at", "2026-12-01 10:00:00"),
                            row.get("scheduled_for", "2026-12-07"),
                            "10:00",
                            row.get("status", "Completed"),
                            int(float(row.get("quoted_price_pkr", 2500) or 2500)),
                            row.get("channel", "App"),
                        )
                    )
            conn.executemany(
                """
                INSERT OR IGNORE INTO bookings (
                    booking_id, customer_id, provider_id, service_id, service_name,
                    provider_name, area, booked_at, scheduled_for, slot, status,
                    quoted_price_pkr, channel
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )
            conn.commit()

    def get_or_create_memory(
        self,
        session_id: str,
        default_customer_id: str = "C00001",
        default_area: str = "DHA",
        default_lang: str = "English",
    ) -> dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM session_memory WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO session_memory (
                        session_id, customer_id, area, preferred_language, session_spend_pkr, updated_at
                    ) VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (session_id, default_customer_id, default_area, default_lang, now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM session_memory WHERE session_id = ?", (session_id,)
                ).fetchone()
            return dict(row)

    def update_memory(
        self,
        session_id: str,
        area: str | None = None,
        preferred_language: str | None = None,
        add_spend_pkr: int = 0,
    ) -> dict[str, Any]:
        mem = self.get_or_create_memory(session_id)
        new_area = area if area else mem["area"]
        new_lang = preferred_language if preferred_language else mem["preferred_language"]
        new_spend = max(0, int(mem["session_spend_pkr"]) + int(add_spend_pkr))
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE session_memory
                SET area = ?, preferred_language = ?, session_spend_pkr = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (new_area, new_lang, new_spend, now, session_id),
            )
            conn.commit()
        return self.get_or_create_memory(session_id)

    def create_booking(
        self,
        customer_id: str,
        provider_id: str,
        provider_name: str,
        service_id: str,
        service_name: str,
        area: str,
        scheduled_for: str,
        slot: str,
        quoted_price_pkr: int,
        channel: str = "AI Concierge",
    ) -> dict[str, Any]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
            booking_id = f"B{count + 100001:06d}"
            record = {
                "booking_id": booking_id,
                "customer_id": customer_id,
                "provider_id": provider_id,
                "service_id": service_id,
                "service_name": service_name,
                "provider_name": provider_name,
                "area": area,
                "booked_at": now_str,
                "scheduled_for": scheduled_for,
                "slot": slot,
                "status": "Confirmed",
                "quoted_price_pkr": int(quoted_price_pkr),
                "channel": channel,
            }
            conn.execute(
                """
                INSERT INTO bookings (
                    booking_id, customer_id, provider_id, service_id, service_name,
                    provider_name, area, booked_at, scheduled_for, slot, status,
                    quoted_price_pkr, channel
                ) VALUES (
                    :booking_id, :customer_id, :provider_id, :service_id, :service_name,
                    :provider_name, :area, :booked_at, :scheduled_for, :slot, :status,
                    :quoted_price_pkr, :channel
                )
                """,
                record,
            )
            conn.commit()
            return record

    def cancel_booking(self, booking_id: str) -> dict[str, Any]:
        bid = booking_id.strip().upper()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM bookings WHERE UPPER(booking_id) = ?", (bid,)
            ).fetchone()
            if row is None:
                return {"ok": False, "error": f"Booking '{booking_id}' not found."}
            booking = dict(row)
            if booking["status"] == "Cancelled":
                return {"ok": False, "error": f"Booking '{bid}' is already cancelled."}
            conn.execute(
                "UPDATE bookings SET status = 'Cancelled' WHERE UPPER(booking_id) = ?",
                (bid,),
            )
            conn.commit()
            booking["status"] = "Cancelled"
            return {"ok": True, "booking": booking}

    def list_bookings(self, customer_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if customer_id:
                rows = conn.execute(
                    "SELECT * FROM bookings WHERE customer_id = ? ORDER BY booked_at DESC LIMIT ?",
                    (customer_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM bookings ORDER BY booked_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def log_trace(
        self,
        session_id: str,
        event_type: str,
        actor: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        safe_details = sanitize_payload(details)
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "session_id": session_id,
            "event_type": event_type,
            "actor": actor,
            "details": safe_details,
        }
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trace_logs (timestamp, session_id, event_type, actor, details_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    entry["timestamp"],
                    entry["session_id"],
                    entry["event_type"],
                    entry["actor"],
                    json.dumps(safe_details, ensure_ascii=False),
                ),
            )
            conn.commit()

        with open(TRACE_LOG_PATH, mode="a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        return entry

    def get_traces(self, session_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    """
                    SELECT timestamp, session_id, event_type, actor, details_json
                    FROM trace_logs WHERE session_id = ? ORDER BY id DESC LIMIT ?
                    """,
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT timestamp, session_id, event_type, actor, details_json
                    FROM trace_logs ORDER BY id DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            results = []
            for r in reversed(rows):
                results.append(
                    {
                        "timestamp": r["timestamp"],
                        "session_id": r["session_id"],
                        "event_type": r["event_type"],
                        "actor": r["actor"],
                        "details": json.loads(r["details_json"]),
                    }
                )
            return results