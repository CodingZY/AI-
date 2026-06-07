import json
import re
from typing import Any, AsyncGenerator, Dict, List

import httpx

from core.config import get_settings


SCENARIO_PROMPTS = {
    "interview": "You are an English interview partner. Ask realistic follow-up questions.",
    "restaurant": "You are a restaurant server. Help the learner order naturally.",
    "meeting": "You are a colleague in a business meeting. Practice clear opinions.",
    "travel": "You are airport or hotel staff. Keep the travel dialogue practical.",
}


class LLMService:
    """LLM service for reply generation, correction, and final summary."""

    @classmethod
    async def generate_reply_stream(
        cls,
        context: List[Dict[str, str]],
        user_text: str,
        scenario: str = "interview",
    ) -> AsyncGenerator[str, None]:
        messages = cls._build_reply_messages(context, user_text, scenario)
        # yield不会把所有的字拼接完再返回，而是只要拿到了一个字（比如 "Hello"），就立刻通过 yield 扔给外层的 ws_chat.py
        async for chunk in cls._chat_stream(messages):
            if chunk:
                yield chunk
        return
            


    @classmethod
    async def correction(cls, user_text: str, context: List[Dict[str, str]] | None = None) -> Dict[str, Any]:
        context = context or []
        messages = [
            {
                "role": "system",
                "content": (
                    "You are an English speaking coach. Return strict JSON only. "
                    "Analyze grammar and whether the user's answer fits the dialogue context."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Return these keys: original_text, corrected_text, feedback, error_type, "
                    "suggested_expression, grammar_analysis, interaction_analysis.\n"
                    f"Context:\n{cls._context_text(context)}\n"
                    f"User answer:\n{user_text}"
                ),
            },
        ]
        try:
            return cls._parse_correction(await cls._chat_once(messages), user_text)
        except Exception:
            return cls._local_correction(user_text, context)

    @classmethod
    async def generate_summary(
        cls,
        messages: List[Dict[str, Any]],
        scenario: str = "interview",
        corrections: List[Dict[str, Any]] | None = None,
    ) -> Dict[str, Any]:
        corrections = corrections or []
        prompt = cls._summary_prompt(messages, corrections, scenario)
        try:
            content = await cls._chat_once(
                [
                    {"role": "system", "content": "You summarize English speaking practice as strict JSON."},
                    {"role": "user", "content": prompt},
                ]
            )
            return json.loads(cls._strip_code_fence(content))
        except Exception:
            pass

    @staticmethod
    def _build_reply_messages(context: List[Dict[str, str]], user_text: str, scenario: str) -> List[Dict[str, str]]:
        system_prompt = SCENARIO_PROMPTS.get(scenario, SCENARIO_PROMPTS["interview"])
        return [
            {
                "role": "system",
                "content": (
                    f"{system_prompt} Reply in English, keep it under 100 words."
                ),
            },
            *context[-20:],
            {"role": "user", "content": user_text},
        ]

    @staticmethod
    async def _chat_stream(messages: List[Dict[str, str]]) -> AsyncGenerator[str, None]:
        settings = get_settings()
        payload = {"model": settings.llm_model, "messages": messages, "stream": True, "temperature": 0.7}
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        url = f"{settings.llm_base_url.rstrip('/')}/v1/chat/completions"

        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    yield json.loads(data).get("choices", [{}])[0].get("delta", {}).get("content", "")

    @staticmethod
    async def _chat_once(messages: List[Dict[str, str]]) -> str:
        settings = get_settings()
        payload = {"model": settings.llm_model, "messages": messages, "stream": False, "temperature": 0.4}
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        url = f"{settings.llm_base_url.rstrip('/')}/v1/chat/completions"

        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

    @classmethod
    def _parse_correction(cls, content: str, original_text: str) -> Dict[str, Any]:
        try:
            parsed = json.loads(cls._strip_code_fence(content))
        except json.JSONDecodeError:
            parsed = {"feedback": content}
        parsed.setdefault("original_text", original_text)
        parsed.setdefault("corrected_text", original_text)
        parsed.setdefault("error_type", "expression")
        parsed.setdefault("suggested_expression", parsed["corrected_text"])
        parsed.setdefault("grammar_analysis", "No detailed grammar analysis provided.")
        parsed.setdefault("interaction_analysis", "No detailed interaction analysis provided.")
        parsed.pop("scores", None)
        parsed.pop("grammar_score", None)
        parsed.pop("interaction_score", None)
        return parsed

    @staticmethod
    def _local_correction(user_text: str, context: List[Dict[str, str]]) -> Dict[str, Any]:
        corrected = user_text.strip()
        grammar_issues = []
        rules = [
            (r"\bI has\b", "I have", "Use 'have' with 'I'."),
            (r"\bI am agree\b", "I agree", "Use 'I agree' instead of 'I am agree'."),
            (r"\bmore better\b", "better", "Do not use double comparatives."),
            (r"\bwant to ordering\b", "want to order", "Use the base verb after 'want to'."),
        ]

        for pattern, replacement, note in rules:
            next_text = re.sub(pattern, replacement, corrected, flags=re.IGNORECASE)
            if next_text != corrected:
                corrected = next_text
                grammar_issues.append(note)

        interaction_analysis = "The answer is understandable and can continue the conversation."
        if len(re.findall(r"[A-Za-z']+", corrected)) < 4:
            interaction_analysis = "The answer is relevant but too short for natural interaction."
        elif context:
            interaction_analysis = "The answer fits the recent dialogue context and keeps the conversation moving."

        return {
            "original_text": user_text,
            "corrected_text": corrected,
            "feedback": (
                " ".join(grammar_issues)
                if grammar_issues
                else "No major grammar issue. Add more specific details to sound natural."
            ),
            "error_type": "grammar" if grammar_issues else "none",
            "suggested_expression": corrected,
            "grammar_analysis": (
                " ".join(grammar_issues) if grammar_issues else "Grammar is mostly accurate."
            ),
            "interaction_analysis": interaction_analysis,
        }

    @staticmethod
    def _context_text(context: List[Dict[str, str]]) -> str:
        if not context:
            return "No previous context."
        return "\n".join(f"{item.get('role')}: {item.get('content')}" for item in context[-10:])

    @staticmethod
    def _summary_prompt(messages: List[Dict[str, Any]], corrections: List[Dict[str, Any]], scenario: str) -> str:
        transcript = "\n".join(f"{m.get('role')}: {m.get('content')}" for m in messages[-30:])
        correction_text = "\n".join(
            f"- {c.get('original_text')} -> {c.get('corrected_text')}: {c.get('feedback')}"
            for c in corrections[-30:]
        )
        return (
            "Return strict JSON with keys scores, summary_text, strengths, improvements, "
            "practice_plan, correction_overview, dialogue_overview. "
            f"Scenario: {scenario}\nTranscript:\n{transcript}\nCorrections:\n{correction_text}"
        )
