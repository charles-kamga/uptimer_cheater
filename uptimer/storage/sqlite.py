"""SQLite storage for UpTimer check history."""

import asyncio
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from ..config.schema import StorageConfig
from ..core.checker import CheckResult


@dataclass
class StoredCheckResult:
    """A check result stored in the database."""
    id: int
    target_name: str
    check_type: str
    timestamp: datetime
    success: bool
    status_code: Optional[int]
    response_time_ms: Optional[float]
    ssl_expiry_days: Optional[int]
    error: Optional[str]
    alert_level: str


class SQLiteStorage:
    """SQLite-based storage for check history."""

    def __init__(self, config: StorageConfig):
        self.config = config
        self.db_path = Path(config.path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS check_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    target_name TEXT NOT NULL,
                    check_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    status_code INTEGER,
                    response_time_ms REAL,
                    ssl_expiry_days INTEGER,
                    error TEXT,
                    alert_level TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_target_timestamp
                ON check_results(target_name, timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp
                ON check_results(timestamp)
            """)
            conn.commit()

    def _get_connection(self) -> sqlite3.Connection:
        """Get a database connection."""
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def store_result(self, result: CheckResult) -> int:
        """Store a check result."""
        conn = self._get_connection()
        cursor = conn.execute(
            """
            INSERT INTO check_results
            (target_name, check_type, timestamp, success, status_code, response_time_ms,
             ssl_expiry_days, error, alert_level)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.target_name,
                result.check_type.value,
                result.timestamp.isoformat(),
                int(result.success),
                result.status_code,
                result.response_time_ms,
                result.ssl_expiry_days,
                result.error,
                result.alert_level.value,
            ),
        )
        conn.commit()
        return cursor.lastrowid

    def store_results(self, results: list[CheckResult]) -> list[int]:
        """Store multiple check results."""
        ids = []
        for result in results:
            ids.append(self.store_result(result))
        return ids

    def get_recent_results(
        self,
        target_name: Optional[str] = None,
        hours: int = 24,
        limit: int = 1000,
    ) -> list[StoredCheckResult]:
        """Get recent check results."""
        conn = self._get_connection()
        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()

        if target_name:
            rows = conn.execute(
                """
                SELECT * FROM check_results
                WHERE target_name = ? AND timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (target_name, since, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM check_results
                WHERE timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (since, limit),
            ).fetchall()

        return [self._row_to_result(row) for row in rows]

    def get_latest_result(self, target_name: str, check_type: str) -> Optional[StoredCheckResult]:
        """Get the latest result for a target/check type."""
        conn = self._get_connection()
        row = conn.execute(
            """
            SELECT * FROM check_results
            WHERE target_name = ? AND check_type = ?
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (target_name, check_type),
        ).fetchone()

        return self._row_to_result(row) if row else None

    def get_uptime_stats(
        self,
        target_name: str,
        check_type: str,
        hours: int = 24,
    ) -> dict:
        """Get uptime statistics for a target."""
        conn = self._get_connection()
        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()

        row = conn.execute(
            """
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as success_count,
                AVG(response_time_ms) as avg_response_time,
                MIN(response_time_ms) as min_response_time,
                MAX(response_time_ms) as max_response_time
            FROM check_results
            WHERE target_name = ? AND check_type = ? AND timestamp >= ?
            """,
            (target_name, check_type, since),
        ).fetchone()

        total = row["total"] or 0
        success = row["success_count"] or 0

        return {
            "target_name": target_name,
            "check_type": check_type,
            "period_hours": hours,
            "total_checks": total,
            "successful_checks": success,
            "failed_checks": total - success,
            "uptime_percentage": (success / total * 100) if total > 0 else 0,
            "avg_response_time_ms": row["avg_response_time"],
            "min_response_time_ms": row["min_response_time"],
            "max_response_time_ms": row["max_response_time"],
        }

    def cleanup_old_results(self) -> int:
        """Remove results older than retention period."""
        conn = self._get_connection()
        cutoff = (datetime.utcnow() - timedelta(days=self.config.retention_days)).isoformat()

        cursor = conn.execute(
            "DELETE FROM check_results WHERE timestamp < ?",
            (cutoff,),
        )
        conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

    def _row_to_result(self, row: sqlite3.Row) -> StoredCheckResult:
        """Convert a database row to a StoredCheckResult."""
        return StoredCheckResult(
            id=row["id"],
            target_name=row["target_name"],
            check_type=row["check_type"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            success=bool(row["success"]),
            status_code=row["status_code"],
            response_time_ms=row["response_time_ms"],
            ssl_expiry_days=row["ssl_expiry_days"],
            error=row["error"],
            alert_level=row["alert_level"],
        )


@asynccontextmanager
async def create_storage(config: StorageConfig):
    """Create storage instance with async context manager."""
    storage = SQLiteStorage(config)
    try:
        yield storage
    finally:
        storage.close()