from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.database import database_health_check
from core.redis_client import redis_health_check
from models.db_models import PracticeRepository
from models.memory_manager import MemoryManager
from services.llm_service import LLMService


router = APIRouter(prefix="/api")


class CreateSessionRequest(BaseModel):
    scenario: str = Field(default="interview", description="interview, restaurant, meeting, or a custom key")
    user_id: Optional[int] = Field(default=None, description="Current user id when authentication is available")


class CreateSessionResponse(BaseModel):
    session_id: str
    scenario: str
    ws_url: str
    status: str


class TextMessageRequest(BaseModel):
    text: str = Field(min_length=1)
    score: Dict[str, Any] = Field(default_factory=dict)


@router.get("/health")
async def health() -> Dict[str, Any]:
    database = database_health_check()
    redis = await redis_health_check()
    ok = database.get("status") in {"ok", "skipped"} and redis.get("status") == "ok"
    return {
        "status": "ok" if ok else "degraded",
        "database": database,
        "redis": redis,
    }


@router.get("/scenarios")
async def scenarios() -> List[Dict[str, str]]:
    return [
        {
            "key": "interview",
            "name": "Interview",
            "description": "Practice behavioral and professional interview answers.",
        },
        {
            "key": "restaurant",
            "name": "Restaurant Ordering",
            "description": "Practice ordering, preferences, and polite requests.",
        },
        {
            "key": "meeting",
            "name": "Business Meeting",
            "description": "Practice opinions, clarification, and follow-up questions.",
        },
        {
            "key": "travel",
            "name": "Airport and hotel",
            "description": "Practice travel situations.",
        },
    ]


@router.post("/sessions", response_model=CreateSessionResponse)
async def create_session(request: CreateSessionRequest) -> CreateSessionResponse:
    session_id = uuid4().hex
    repository = PracticeRepository()
    session = repository.create_session(session_id, request.scenario, user_id=request.user_id)
    return CreateSessionResponse(
        session_id=session_id,
        scenario=session["scenario"],
        ws_url=f"/ws/practice/{session_id}",
        status=session["status"],
    )


# 查看用户前10条历史会话总结
@router.get("/sessions")
async def list_sessions(
    limit: int = Query(default=10),
    user_id: Optional[int] = Query(default=None),
) -> List[Dict[str, Any]]:
    return PracticeRepository().list_sessions(limit=limit, user_id=user_id)


# 总结
@router.post("/sessions/{session_id}/summary")
async def finish_session(session_id: str) -> Dict[str, Any]:
    repository = PracticeRepository()
    session = repository.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    memory = MemoryManager(session_id, repository)
    messages = await memory.get_current_messages()
    corrections = await memory.get_current_corrections()
    summary = await LLMService.generate_summary(messages, session["scenario"], corrections)
    summary["session_metrics"] = build_session_metrics(session, messages, corrections)
    await memory.compress_and_save(summary)
    return {"session_id": session_id, "summary": summary}


# 查看当前会话总结
@router.get("/sessions/{session_id}/summary")
async def get_summary(
    session_id: str,
    user_id: Optional[int] = Query(default=None),
) -> Dict[str, Any]:
    repository = PracticeRepository()
    summary = repository.get_summary(session_id, user_id=user_id)
    if not summary:
        raise HTTPException(status_code=404, detail="Summary not found")
    return {"session_id": session_id, "summary": summary}


def build_session_metrics(
    session: Dict[str, Any],
    messages: List[Dict[str, Any]],
    corrections: List[Dict[str, Any]],
) -> Dict[str, Any]:
    user_turn_count = sum(1 for item in messages if item.get("role") == "user")
    assistant_turn_count = sum(1 for item in messages if item.get("role") == "assistant")
    duration_minutes = calculate_duration_minutes(session.get("created_at"), bool(messages))

    return {
        "scenario": session.get("scenario", "interview"),
        "dialogue_turns": user_turn_count,
        "user_turn_count": user_turn_count,
        "assistant_turn_count": assistant_turn_count,
        "message_count": len([item for item in messages if item.get("role") != "system"]),
        "duration_minutes": duration_minutes,
        "correction_count": len(corrections),
    }


def calculate_duration_minutes(created_at: Any, has_messages: bool) -> int:
    if not created_at:
        return 1 if has_messages else 0

    try:
        started_at = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
    except ValueError:
        return 1 if has_messages else 0

    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    elapsed_seconds = max(0, (datetime.now(timezone.utc) - started_at).total_seconds())
    if elapsed_seconds == 0:
        return 1 if has_messages else 0
    return max(1, round(elapsed_seconds / 60))
