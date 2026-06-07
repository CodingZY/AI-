import hashlib
import hmac
import json
from base64 import b64decode, b64encode
from email.utils import formatdate
from typing import AsyncGenerator
from urllib.parse import urlencode, urlparse

from core.config import get_settings

try:
    import websockets
except ImportError:  # pragma: no cover
    websockets = None


class TTSService:
    """Text-to-speech service. Yields audio bytes when XFYUN credentials are configured."""

    @classmethod
    async def synthesize_stream(cls, text: str) -> AsyncGenerator[bytes, None]:
        settings = get_settings()
        if not text.strip() or not settings.has_xfyun_credentials:
            return

        if websockets is None:
            raise RuntimeError("websockets is required for XFYUN TTS.")

        # XFYUN TTS returns base64 audio chunks over websocket.
        auth_url = cls._build_auth_url(settings.xfyun_tts_url, settings.xfyun_api_key, settings.xfyun_api_secret)
        request = {
            "common": {"app_id": settings.xfyun_app_id},
            "business": {
                "aue": "raw",
                "auf": "audio/L16;rate=16000",
                "vcn": settings.xfyun_tts_voice,
                "tte": "UTF8",
            },
            "data": {"status": 2, "text": b64encode(text.encode("utf-8")).decode("ascii")},
        }

        async with websockets.connect(auth_url, ping_interval=None) as ws:
            await ws.send(json.dumps(request, ensure_ascii=False))
            async for raw_message in ws:
                response = json.loads(raw_message)
                if response.get("code", 0) != 0:
                    raise RuntimeError(response.get("message", "XFYUN TTS failed"))
                audio = response.get("data", {}).get("audio")
                if audio:
                    yield b64decode(audio)
                if response.get("data", {}).get("status") == 2:
                    break

    @staticmethod
    def _build_auth_url(base_url: str, api_key: str, api_secret: str) -> str:
        parsed = urlparse(base_url)
        date = formatdate(usegmt=True)
        signature_origin = f"host: {parsed.netloc}\ndate: {date}\nGET {parsed.path} HTTP/1.1"
        signature_sha = hmac.new(api_secret.encode("utf-8"), signature_origin.encode("utf-8"), hashlib.sha256).digest()
        authorization = (
            f'api_key="{api_key}", algorithm="hmac-sha256", '
            f'headers="host date request-line", signature="{b64encode(signature_sha).decode("ascii")}"'
        )
        query = urlencode(
            {
                "authorization": b64encode(authorization.encode("utf-8")).decode("ascii"),
                "date": date,
                "host": parsed.netloc,
            }
        )
        return f"{base_url}?{query}"
