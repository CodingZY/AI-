from typing import Any, Dict

from core.config import get_settings

try:
    import redis.asyncio as redis
except ImportError:  # pragma: no cover
    redis = None


_redis_client = None


async def get_redis():
    global _redis_client
    if redis is None:
        return None

    if _redis_client is None:
        settings = get_settings()
        _redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)

    try:
        await _redis_client.ping()
    except Exception:
        return None
    return _redis_client


async def redis_health_check() -> Dict[str, Any]:
    if redis is None:
        return {"status": "error", "message": "redis package is not installed."}

    client = await get_redis()
    if client is None:
        return {"status": "error", "message": "Redis is not reachable."}

    try:
        pong = await client.ping()
        return {"status": "ok", "ping": bool(pong)}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


async def close_redis() -> None:
    global _redis_client
    if _redis_client is None:
        return

    try:
        await _redis_client.aclose()
    finally:
        _redis_client = None
