import asyncio
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from core.config import get_settings
from models.db_models import PracticeRepository
from models.memory_manager import MemoryManager
from services.asr_service import ASRService
from services.llm_service import LLMService
from services.tts_service import TTSService


router = APIRouter()

# WebSocket 的主监听函数，负责管理用户连接和分发不同类型的数据流。
@router.websocket("/ws/practice/{session_id}")
async def practice_websocket(websocket: WebSocket, session_id: str):
    await websocket.accept()

    repository = PracticeRepository()
    session = repository.get_session(session_id)
    if not session:
        await send_json(websocket, {"type": "error", "message": "Session not found. Create a session first."})
        await websocket.close()
        return

    memory = MemoryManager(session_id, repository)
    scenario = session["scenario"]
    dialogue_goal = ""
    send_lock = asyncio.Lock()
    settings = get_settings()

    await send_json(websocket, {"type": "session_ready", "session_id": session_id, "scenario": scenario}, send_lock)

    try:
        while True:
            message = await websocket.receive()

            if message.get("bytes") is not None:
                await ASRService.push_audio(session_id, message["bytes"], is_final=False)
                continue

            if message.get("text") is None:
                continue

            payload = parse_payload(message["text"])
            action = payload.get("action") or payload.get("type")

            if action == "start_session":
                dialogue_goal = payload.get("prompt") or payload.get("goal") or ""
                await send_json(websocket, {"type": "session_started", "scenario": scenario}, send_lock)
            elif action == "start_speaking":
                await send_json(websocket, {"type": "asr_temp", "text": ""}, send_lock)
            elif action == "stop_speaking":
                try:
                    result = await asyncio.wait_for(
                        ASRService.push_audio(session_id, b"", is_final=True),
                        timeout=settings.asr_final_timeout_seconds,
                    )
                except asyncio.TimeoutError:
                    ASRService.clear_session(session_id)
                    await send_json(
                        websocket,
                        {
                            "type": "asr_timeout",
                            "message": "没听清，请重试。",
                        },
                        send_lock,
                    )
                    continue
                if not result.get("recognized", True) or not result.get("text", "").strip():
                    await send_json(
                        websocket,
                        {
                            "type": "asr_empty",
                            "message": "没有识别到有效语音，请重新说一遍。",
                        },
                        send_lock,
                    )
                    continue
                await handle_user_text(
                    websocket,
                    session_id,
                    scenario,
                    dialogue_goal,
                    memory,
                    result["text"],
                    result.get("score", {}),
                    send_lock,
                )

    except WebSocketDisconnect:
        ASRService.clear_session(session_id)
    except RuntimeError:
        ASRService.clear_session(session_id)


async def handle_user_text(
    websocket: WebSocket,
    session_id: str,
    scenario: str,
    dialogue_goal: str,
    memory: MemoryManager,
    user_text: str,
    score: Dict[str, Any],
    send_lock: asyncio.Lock,
) -> None:
# 首先把用户的原话和发音评分存入记忆库，并下发给前端（asr_final 和 scores），让前端更新聊天气泡和分数面板。
    await memory.append_message({"role": "user", "content": user_text, "score": score})
    if not await send_json(websocket, {"type": "asr_final", "text": user_text, "score": score}, send_lock):
        return
    if not await send_json(websocket, {"type": "scores", "scores": score}, send_lock):
        return

# 【副轨】异步纠错：通过 asyncio.create_task 创建了一个后台任务去执行 send_correction（语法纠错）。
    correction_task = asyncio.create_task(send_correction(websocket, session_id, memory, user_text, send_lock))
    try:
        await reply_to_user(websocket, session_id, scenario, dialogue_goal, memory, user_text, send_lock)
        await correction_task
    finally:
        if not correction_task.done():
            correction_task.cancel()


async def reply_to_user(
    websocket: WebSocket,
    session_id: str,
    scenario: str,
    dialogue_goal: str,
    memory: MemoryManager,
    user_text: str,
    send_lock: asyncio.Lock,
) -> None:
# 从 Redis 获取最近 20 条对话历史，
# 如果有预设的 dialogue_goal（比如“模拟面试”），则作为 system prompt 强行塞入对话最前面，确保 AI 不偏题。
    context = await memory.get_context(limit=20)
    if dialogue_goal:
        context = [{"role": "system", "content": dialogue_goal}, *context]
    reply = ""

    async for chunk in LLMService.generate_reply_stream(context, user_text, scenario):
        reply += chunk
        if not await send_json(websocket, {"type": "llm_text_chunk", "text": chunk}, send_lock):
            return

    if not await stream_tts_audio(websocket, reply, send_lock):
        return

    await memory.append_message({"role": "assistant", "content": reply})
    await send_json(websocket, {"type": "llm_done", "text": reply, "session_id": session_id}, send_lock)


async def send_correction(
    websocket: WebSocket,
    session_id: str,
    memory: MemoryManager,
    user_text: str,
    send_lock: asyncio.Lock,
) -> None:
    context = await memory.get_context(limit=20)
    correction = await LLMService.correction(user_text, context=context)
    if is_perfect_correction(correction):
        await send_json(websocket, {"type": "correction_perfect", **correction}, send_lock)
        return
    await memory.append_correction(correction)
    PracticeRepository().save_correction(session_id, correction)
    await send_json(websocket, {"type": "correction", **correction}, send_lock)


async def stream_tts_audio(
    websocket: WebSocket,
    text: str,
    send_lock: asyncio.Lock,
) -> bool:
    if not text.strip():
        return True
    if not await send_json(
        websocket,
        {
            "type": "tts_audio_start",
            "format": "pcm_s16le",
            "sample_rate": 16000,
            "channels": 1,
        },
        send_lock,
    ):
        return False
    try:
        async for audio in TTSService.synthesize_stream(text):
            if not await send_bytes(websocket, audio, send_lock):
                return False
    except RuntimeError as exc:
        await send_json(websocket, {"type": "tts_error", "message": str(exc)}, send_lock)
        return await send_json(websocket, {"type": "tts_audio_end"}, send_lock)
    return await send_json(websocket, {"type": "tts_audio_end"}, send_lock)


def is_perfect_correction(correction: Dict[str, Any]) -> bool:
    status = str(correction.get("status", "")).lower()
    error_type = str(correction.get("error_type", "")).lower()
    feedback = str(correction.get("feedback", "")).strip().lower()
    return status == "perfect" or error_type in {"perfect", "none"} or feedback == "perfect"


async def send_json(
    websocket: WebSocket,
    payload: Dict[str, Any],
    send_lock: Optional[asyncio.Lock] = None,
) -> bool:
    if websocket.application_state != WebSocketState.CONNECTED:
        return False
    data = json.dumps(payload, ensure_ascii=False)
    if send_lock is None:
        try:
            await websocket.send_text(data)
            return True
        except (RuntimeError, WebSocketDisconnect):
            return False
    try:
        async with send_lock:
            if websocket.application_state != WebSocketState.CONNECTED:
                return False
            await websocket.send_text(data)
            return True
    except (RuntimeError, WebSocketDisconnect):
        return False


async def send_bytes(
    websocket: WebSocket,
    payload: bytes,
    send_lock: asyncio.Lock,
) -> bool:
    if websocket.application_state != WebSocketState.CONNECTED:
        return False
    try:
        async with send_lock:
            if websocket.application_state != WebSocketState.CONNECTED:
                return False
            await websocket.send_bytes(payload)
            return True
    except (RuntimeError, WebSocketDisconnect):
        return False


def parse_payload(raw: str) -> Dict[str, Any]:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {"type": "text", "text": raw}
    return payload if isinstance(payload, dict) else {"type": "text", "text": str(payload)}
