import json
import asyncio
from typing import Any, Dict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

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

    await send_json(websocket, {"type": "session_ready", "session_id": session_id, "scenario": scenario})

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
                await send_json(websocket, {"type": "session_started", "scenario": scenario})
            elif action == "start_speaking":
                await send_json(websocket, {"type": "asr_temp", "text": ""})
            elif action == "stop_speaking":
                result = await ASRService.push_audio(session_id, b"", is_final=True)
                await handle_user_text(
                    websocket,
                    session_id,
                    scenario,
                    dialogue_goal,
                    memory,
                    result["text"],
                    result.get("score", {}),
                )

    except WebSocketDisconnect:
        ASRService.clear_session(session_id)


async def handle_user_text(
    websocket: WebSocket,
    session_id: str,
    scenario: str,
    dialogue_goal: str,
    memory: MemoryManager,
    user_text: str,
    score: Dict[str, Any],
) -> None:
# 首先把用户的原话和发音评分存入记忆库，并下发给前端（asr_final 和 scores），让前端更新聊天气泡和分数面板。
    await memory.append_message({"role": "user", "content": user_text, "score": score})
    await send_json(websocket, {"type": "asr_final", "text": user_text, "score": score})
    await send_json(websocket, {"type": "scores", "scores": score})

# 【副轨】异步纠错：通过 asyncio.create_task 创建了一个后台任务去执行 send_correction（语法纠错）。
    correction_task = asyncio.create_task(send_correction(websocket, session_id, memory, user_text))
    await reply_to_user(websocket, session_id, scenario, dialogue_goal, memory, user_text)
    await correction_task


async def reply_to_user(
    websocket: WebSocket,
    session_id: str,
    scenario: str,
    dialogue_goal: str,
    memory: MemoryManager,
    user_text: str,
) -> None:
# 从 Redis 获取最近 20 条对话历史，
# 如果有预设的 dialogue_goal（比如“模拟面试”），则作为 system prompt 强行塞入对话最前面，确保 AI 不偏题。
    context = await memory.get_context(limit=20)
    if dialogue_goal:
        context = [{"role": "system", "content": dialogue_goal}, *context]
    reply = ""

# 先用 send_json 把这个词发给前端 (llm_text_chunk)，让前端实现打字机效果。
# 同时把这个词丢给语音合成引擎（TTS）。TTS 合成出一小段音频后，立即通过 websocket.send_bytes(audio) 以二进制形式发给前端播放。
    async for chunk in LLMService.generate_reply_stream(context, user_text, scenario):
        reply += chunk
        await send_json(websocket, {"type": "llm_text_chunk", "text": chunk})
        async for audio in TTSService.synthesize_stream(chunk):
            await websocket.send_bytes(audio)

    await memory.append_message({"role": "assistant", "content": reply})
    await send_json(websocket, {"type": "llm_done", "text": reply, "session_id": session_id})


async def send_correction(websocket: WebSocket, session_id: str, memory: MemoryManager, user_text: str) -> None:
    correction = await LLMService.correction(user_text)
    await memory.append_correction(correction)
    PracticeRepository().save_correction(session_id, correction)
    await send_json(websocket, {"type": "correction", **correction})


async def send_json(websocket: WebSocket, payload: Dict[str, Any]) -> None:
    await websocket.send_text(json.dumps(payload, ensure_ascii=False))


def parse_payload(raw: str) -> Dict[str, Any]:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {"type": "text", "text": raw}
    return payload if isinstance(payload, dict) else {"type": "text", "text": str(payload)}
