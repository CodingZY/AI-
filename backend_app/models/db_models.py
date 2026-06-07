import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional

from core.database import get_mysql_connection


_active_sessions: Dict[str, Dict[str, Any]] = {}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PracticeRepository:
    """MySQL repository aligned with core/sql.md.

    Live dialogue is stored in Redis. MySQL stores corrections and final summary JSON only.
    The compressed dialogue content is inside summary.dialogue_overview.compressed_content.
    """

    def create_session(self, session_id: str, scenario: str, user_id: Optional[int] = None) -> Dict[str, Any]:
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "scenario": scenario,
            "created_at": utc_now_iso(),
            "status": "active",
        }
        _active_sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        return _active_sessions.get(session_id)


    def list_sessions(self, limit: int = 10, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        params: List[Any] = []
        user_filter = ""
        if user_id is not None:
            user_filter = "WHERE user_id = %s"
            params.append(user_id)
        params.append(limit)

        with get_mysql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT session_id, user_id, summary, created_at
                    FROM practice_summaries
                    {user_filter}
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    tuple(params),
                )
                rows = cursor.fetchall()

        sessions = [self._session_from_summary_row(row) for row in rows]
        return sessions

    def save_summary(self, session_id: str, summary: Dict[str, Any]) -> Dict[str, Any]:
        with get_mysql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO practice_summaries (session_id, user_id, summary)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE user_id = VALUES(user_id), summary = VALUES(summary)
                    """,
                    (
                        session_id,
                        self._user_id_for_summary(session_id, summary),
                        json.dumps(summary, ensure_ascii=False),
                    ),
                )
            conn.commit()

        if session_id in _active_sessions:
            _active_sessions.pop(session_id, None)
        return summary

    def save_correction(self, session_id: str, correction: Dict[str, Any]) -> None:
        with get_mysql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO corrections
                      (session_id, user_id, error_type, original_text, corrected_text, feedback, suggested_expression)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        session_id,
                        self._user_id_for_session(session_id),
                        correction.get("error_type") or "expression",
                        correction.get("original_text") or "",
                        correction.get("corrected_text") or "",
                        correction.get("feedback"),
                        correction.get("suggested_expression"),
                    ),
                )
            conn.commit()


    @classmethod
    def _session_from_summary_row(cls, row: Mapping[str, Any]) -> Dict[str, Any]:
        summary = cls._json_loads(row.get("summary"), {})
        dialogue = summary.get("dialogue_overview", {})
        created_at = cls._serialize_datetime(row.get("created_at"))
        return {
            "session_id": row["session_id"],
            "user_id": row.get("user_id"),
            "scenario": dialogue.get("scenario", "interview"),
            "created_at": created_at,
            "status": "completed",
        }

    @staticmethod
    def _user_id_for_summary(session_id: str, summary: Dict[str, Any]) -> Optional[int]:
        if session_id in _active_sessions:
            return _active_sessions[session_id].get("user_id")
        return summary.get("user_id")

    @staticmethod
    def _user_id_for_session(session_id: str) -> Optional[int]:
        if session_id in _active_sessions:
            return _active_sessions[session_id].get("user_id")
        return None

    @staticmethod
    def _json_loads(value: Any, default: Any) -> Any:
        if value is None or value == "":
            return default
        if isinstance(value, (dict, list)):
            return value
        return json.loads(value)

    @staticmethod
    def _serialize_datetime(value: Any) -> Any:
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value
