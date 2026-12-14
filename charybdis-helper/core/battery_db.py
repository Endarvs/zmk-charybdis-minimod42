"""SQLite Battery History Manager for Charybdis Helper.
Logs hourly battery readings and provides 24h / 7d / 30d / 90d history for graphs.
"""

from __future__ import annotations
import csv
import math
import random
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DB_PATH = Path(__file__).resolve().parent.parent / "battery_history.sqlite"


def lipo_voltage_estimate(level: int) -> float:
    """Approximate LiPo 1S voltage from percentage (0-100%)."""
    # 3.2V (empty) to 4.2V (full) non-linear discharge approximation
    pct = max(0, min(100, level)) / 100.0
    if pct > 0.8:
        return 4.00 + (pct - 0.8) * 1.0  # 4.0V - 4.2V
    elif pct > 0.2:
        return 3.70 + (pct - 0.2) * 0.5  # 3.7V - 4.0V (flat plateau)
    else:
        return 3.20 + pct * 2.5          # 3.2V - 3.7V (steep cliff)


class BatteryDatabase:
    """Handles persistence and retrieval of split battery telemetry."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS battery_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    half TEXT NOT NULL,
                    level INTEGER NOT NULL,
                    voltage REAL,
                    charging INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_battery_ts_half
                ON battery_logs(timestamp, half)
                """
            )
            conn.commit()

    def log_reading(
        self,
        half: str,
        level: int,
        voltage: Optional[float] = None,
        charging: bool = False,
        timestamp: Optional[int] = None,
    ) -> None:
        """Records a single battery sample. Avoids logging if duplicate within last 30 minutes."""
        ts = int(time.time()) if timestamp is None else timestamp
        half = half.lower()
        level = max(0, min(100, int(level)))
        v = voltage if voltage is not None else round(lipo_voltage_estimate(level), 3)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Check for very recent duplicate (< 30 min)
            cursor.execute(
                """
                SELECT timestamp, level FROM battery_logs
                WHERE half = ? ORDER BY timestamp DESC LIMIT 1
                """,
                (half,),
            )
            row = cursor.fetchone()
            if row and (ts - row["timestamp"]) < 1800 and row["level"] == level:
                return  # Skip duplicate within 30 min

            cursor.execute(
                """
                INSERT INTO battery_logs (timestamp, half, level, voltage, charging)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ts, half, level, v, 1 if charging else 0),
            )
            conn.commit()

    def get_latest(self, half: str) -> Optional[Dict]:
        """Fetch latest reading for a specific half."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT timestamp, half, level, voltage, charging
                FROM battery_logs
                WHERE half = ?
                ORDER BY timestamp DESC LIMIT 1
                """,
                (half.lower(),),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_history(
        self,
        days: int = 90,
    ) -> Dict[str, List[Tuple[float, int, float, bool]]]:
        """Returns dict {'left': [(ts, pct, v, chg)], 'right': [...] for the given day window."""
        cutoff = int(time.time()) - (days * 86400)
        res: Dict[str, List[Tuple[float, int, float, bool]]] = {
            "left": [],
            "right": [],
        }

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT timestamp, half, level, voltage, charging
                FROM battery_logs
                WHERE timestamp >= ?
                ORDER BY timestamp ASC
                """,
                (cutoff,),
            )
            for row in cursor.fetchall():
                h = row["half"].lower()
                if h in res:
                    res[h].append(
                        (
                            row["timestamp"],
                            row["level"],
                            row["voltage"] or lipo_voltage_estimate(row["level"]),
                            bool(row["charging"]),
                        )
                    )
        return res

    def count(self) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM battery_logs")
            return cursor.fetchone()[0]

    def clear_all(self) -> None:
        """Deletes all records from battery_logs."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM battery_logs")
            conn.commit()

    def seed_sample_data_if_empty(self) -> None:
        """No-op: fake sample generation has been permanently disabled."""
        pass

    def export_csv(self, target_path: Path) -> int:
        """Export all logs to CSV file."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, datetime(timestamp, 'unixepoch', 'localtime') as date_time,
                       half, level, voltage, charging
                FROM battery_logs ORDER BY timestamp ASC
                """
            )
            rows = cursor.fetchall()

        with open(target_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["ID", "DateTime", "Half", "BatteryPercent", "Voltage", "IsCharging"])
            for r in rows:
                writer.writerow([r["id"], r["date_time"], r["half"], r["level"], r["voltage"], r["charging"]])

        return len(rows)


battery_db = BatteryDatabase()
