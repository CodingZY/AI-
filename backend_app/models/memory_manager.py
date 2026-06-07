import json
from collections import defaultdict
from typing import Any, Dict, List, Optional

from core.config import get_settings
from core.redis_client import get_redis
from models.db_models import PracticeRepository


_memory_fallback: Dict[str, List[str]] = defaultdict(list)


class MemoryManager:
    def __init__(self, session_id: str, repository: Optional[PracticeRepository] = None):
        self.session_id = session_id
        self.settings = get_settings()
        self.repository = repository or PracticeRepository()
        self.history_key = f"practice:history:{session_id}"
        self.corrections_key = f"practice:corrections:{session_id}"

    async def append_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        await self._append_json(self.history_key, message)
        return message

    async def append_correction(self, correction: Dict[str, Any]) -> Dict[str, Any]:
        await self._append_json(self.corrections_key, correction)
        return correction

    async def _append_json(self, key: str, payload: Dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False)
        redis_client = await get_redis()
        if redis_client:
            await redis_client.rpush(key, encoded)
            await redis_client.expire(key, self.settings.redis_ttl_seconds)
        else:
            _memory_fallback[key].append(encoded)

    async def get_context(self, limit: Optional[int] = None) -> List[Dict[str, str]]:
        return await self._get_json_list(self.history_key, limit=limit or 20)

    async def get_current_messages(self) -> List[Dict[str, Any]]:
        return await self._get_json_list(self.history_key)

    async def get_current_corrections(self) -> List[Dict[str, Any]]:
        return await self._get_json_list(self.corrections_key)

    async def get_messages(self) -> List[Dict[str, Any]]:
        messages = await self.get_current_messages()
        if messages:
            return messages
        return self.repository.get_messages(self.session_id)

    async def _get_json_list(self, key: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        redis_client = await get_redis()
        if redis_client:
            if limit:
                raw_items = await redis_client.lrange(key, -limit, -1)
            else:
                raw_items = await redis_client.lrange(key, 0, -1)
        else:
            raw = _memory_fallback.get(key, [])
            raw_items = raw[-limit:] if limit else list(raw)

        items: List[Dict[str, Any]] = []
        for raw_item in raw_items:
            try:
                items.append(json.loads(raw_item))
            except json.JSONDecodeError:
                continue
        return items


    async def compress_and_save(self, summary: Dict[str, Any]) -> Dict[str, Any]:
        self.repository.save_summary(self.session_id, summary)
        await self.clear()
        return summary

    async def clear(self) -> None:
        redis_client = await get_redis()
        if redis_client:
            await redis_client.delete(self.history_key)
            await redis_client.delete(self.corrections_key)
        else:
            _memory_fallback.pop(self.history_key, None)
            _memory_fallback.pop(self.corrections_key, None)



    
