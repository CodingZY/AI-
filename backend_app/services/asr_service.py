import hashlib
import hmac
import json
import math
import re
import xml.etree.ElementTree as ET
from base64 import b64decode, b64encode
from collections import defaultdict
from dataclasses import dataclass, field
from email.utils import formatdate
from typing import Any, Dict
from urllib.parse import urlencode, urlparse

from core.config import get_settings

try:
    import websockets
except ImportError:  # pragma: no cover
    websockets = None


@dataclass
class ASRSessionState:
    chunks: list[bytes] = field(default_factory=list)
    bytes_received: int = 0
    latest_text: str = ""


class ASRService:
    """Speech-to-text and speech-evaluation service."""

    MAX_RECORDING_SECONDS = 60
    PCM_BYTES_PER_SECOND = 16000 * 2
    FRAME_BYTES = 1280
    _sessions: Dict[str, ASRSessionState] = defaultdict(ASRSessionState)

    @classmethod
    async def push_audio(cls, session_id: str, audio_chunk: bytes, is_final: bool = False) -> Dict[str, Any]:
        state = cls._sessions[session_id]
        state.chunks.append(audio_chunk)
        state.bytes_received += len(audio_chunk)

        # One recording is limited to 60s of 16k mono PCM.
        max_recording_bytes = cls.MAX_RECORDING_SECONDS * cls.PCM_BYTES_PER_SECOND
        max_buffer_bytes = min(get_settings().max_audio_buffer_bytes, max_recording_bytes)
        if state.bytes_received > max_buffer_bytes:
            cls.clear_session(session_id)
            raise ValueError("Single recording cannot exceed 60 seconds.")

        text = cls._decode_text(audio_chunk)
        if text:
            state.latest_text = text

        if not is_final:
            return {"is_final": False, "text": state.latest_text, "score": {}}

        full_audio = b"".join(state.chunks)
        settings = get_settings()
        final_text = cls._decode_text(full_audio) or state.latest_text

        # IAT recognizes text, then ISE scores pronunciation and fluency.
        if not final_text and settings.has_xfyun_credentials:
            final_text = await cls._xfyun_iat_once(full_audio)
        final_text = (final_text or "").strip()
        if not final_text:
            cls.clear_session(session_id)
            return {"is_final": True, "text": "", "score": {}, "recognized": False}

        score = cls.evaluate_pronunciation(full_audio, final_text)
        if settings.has_xfyun_credentials:
            score.update(await cls._xfyun_ise_once(full_audio, final_text))

        cls.clear_session(session_id)
        return {"is_final": True, "text": final_text, "score": score}

    @classmethod
    async def transcribe_text(cls, text: str) -> Dict[str, Any]:
        clean_text = text.strip()
        return {
            "is_final": True,
            "text": clean_text,
            "score": cls.evaluate_pronunciation(clean_text.encode("utf-8"), clean_text),
        }

    @classmethod
    def clear_session(cls, session_id: str) -> None:
        cls._sessions.pop(session_id, None)

    @staticmethod
    def _decode_text(payload: bytes) -> str:
        try:
            text = payload.decode("utf-8").strip()
        except UnicodeDecodeError:
            return ""
        return text if text and sum(ch.isprintable() for ch in text) / len(text) > 0.9 else ""

    @staticmethod
    def evaluate_pronunciation(audio: bytes, text: str) -> Dict[str, Any]:
        # Local fallback. The stored message score always keeps these four fields.
        words = re.findall(r"[A-Za-z']+", text)
        word_count = len(words)
        unique_words = len({word.lower() for word in words})
        duration_seconds = max(len(audio) / 32000, 0.8)
        words_per_minute = word_count / duration_seconds * 60

        pace_penalty = min(22, abs(words_per_minute - 125) / 6) if word_count else 18
        vocabulary_bonus = min(12, unique_words * 0.8)
        return {
            "pronunciation": max(55, min(96, round(84 - pace_penalty + vocabulary_bonus))),
            "fluency": max(55, min(96, round(82 - pace_penalty + min(word_count, 15) * 0.7))),
            "grammar": max(55, min(95, round(80 + min(word_count, 12) * 0.8))),
            "vocabulary": max(55, min(94, round(74 + vocabulary_bonus))),
        }

    @classmethod
    async def _xfyun_iat_once(cls, audio: bytes) -> str:
        if websockets is None or not audio:
            return ""

        settings = get_settings()
        auth_url = cls._build_auth_url(settings.xfyun_asr_url, settings.xfyun_api_key, settings.xfyun_api_secret)
        transcript: list[str] = []

        try:
            async with websockets.connect(auth_url, ping_interval=None) as ws:
                first = True
                for status, chunk in cls._audio_frames(audio):
                    request: Dict[str, Any] = {
                        "data": {
                            "status": status,
                            "format": "audio/L16;rate=16000",
                            "encoding": "raw",
                            "audio": b64encode(chunk).decode("ascii"),
                        }
                    }
                    if first:
                        request["common"] = {"app_id": settings.xfyun_app_id}
                        request["business"] = {
                            "language": "en_us",
                            "domain": "iat",
                            "accent": "mandarin",
                            "vad_eos": 1800,
                        }
                        first = False
                    await ws.send(json.dumps(request, ensure_ascii=False))

                async for raw_message in ws:
                    response = json.loads(raw_message)
                    if response.get("code", 0) != 0:
                        return ""
                    transcript.append(cls._parse_iat_result(response.get("data", {}).get("result", {})))
                    if response.get("data", {}).get("status") == 2:
                        break
        except Exception:
            return ""

        return "".join(transcript).strip()

    @classmethod
    async def _xfyun_ise_once(cls, audio: bytes, text: str) -> Dict[str, Any]:
        if websockets is None or not audio or not text.strip():
            return {}

        settings = get_settings()
        auth_url = cls._build_auth_url(settings.xfyun_ise_url, settings.xfyun_api_key, settings.xfyun_api_secret)

        try:
            async with websockets.connect(auth_url, ping_interval=None) as ws:
                # ISE sends a parameter frame, audio frames, then one end frame.
                await ws.send(
                    json.dumps(
                        {
                            "common": {"app_id": settings.xfyun_app_id},
                            "business": {
                                "sub": "ise",
                                "ent": "en_vip",
                                "category": "read_sentence",
                                "cmd": "ssb",
                                "auf": "audio/L16;rate=16000",
                                "aue": "raw",
                                "rstcd": "utf8",
                                "tte": "utf-8",
                                "text": "\ufeff" + text.strip(),
                            },
                            "data": {"status": 0, "data": ""},
                        },
                        ensure_ascii=False,
                    )
                )

                first_audio = True
                for chunk in cls._raw_audio_chunks(audio):
                    await ws.send(
                        json.dumps(
                            {
                                "business": {"cmd": "auw", "aus": 1 if first_audio else 2, "aue": "raw"},
                                "data": {
                                    "status": 1,
                                    "data": b64encode(chunk).decode("ascii"),
                                    "data_type": 1,
                                    "encoding": "raw",
                                },
                            },
                            ensure_ascii=False,
                        )
                    )
                    first_audio = False

                await ws.send(
                    json.dumps(
                        {
                            "business": {"cmd": "auw", "aus": 4, "aue": "raw"},
                            "data": {"status": 2, "data": "", "data_type": 1, "encoding": "raw"},
                        },
                        ensure_ascii=False,
                    )
                )

                async for raw_message in ws:
                    response = json.loads(raw_message)
                    if response.get("code", 0) != 0:
                        return {}
                    data = response.get("data", {})
                    if data.get("status") == 2:
                        xml_text = b64decode(data.get("data", "")).decode("utf-8", errors="ignore")
                        return cls._parse_ise_result(xml_text)
        except Exception:
            return {}

        return {}

    @staticmethod
    def _parse_iat_result(result: Dict[str, Any]) -> str:
        words: list[str] = []
        for segment in result.get("ws", []):
            candidates = segment.get("cw", [])
            if candidates:
                words.append(candidates[0].get("w", ""))
        return "".join(words)

    @staticmethod
    def _parse_ise_result(xml_text: str) -> Dict[str, Any]:
        try:
            root = ET.fromstring(xml_text.lstrip("\ufeff"))
        except ET.ParseError:
            return {}

        attrs: Dict[str, str] = {}
        for node in root.iter():
            attrs.update(node.attrib)

        def score(*names: str) -> int | None:
            for name in names:
                value = attrs.get(name)
                if value is not None:
                    return max(0, min(100, round(float(value))))
            return None

        result: Dict[str, Any] = {}
        pronunciation = score("accuracy_score", "phone_score", "total_score")
        fluency = score("fluency_score")
        if pronunciation is not None:
            result["pronunciation"] = pronunciation
        if fluency is not None:
            result["fluency"] = fluency
        return result

    @classmethod
    def _audio_frames(cls, audio: bytes):
        chunks = list(cls._raw_audio_chunks(audio))
        if not chunks:
            yield 2, b""
            return

        for index, chunk in enumerate(chunks):
            if index == 0:
                status = 0
            elif index == len(chunks) - 1:
                status = 2
            else:
                status = 1
            yield status, chunk

    @classmethod
    def _raw_audio_chunks(cls, audio: bytes):
        for index in range(0, len(audio), cls.FRAME_BYTES):
            yield audio[index : index + cls.FRAME_BYTES]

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
