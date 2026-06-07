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
                    "Only give correction when the user's sentence has a real grammar error, "
                    "unclear meaning, or a clearly less natural word choice that should be replaced. "
                    "If the sentence is grammatically correct and natural enough for the dialogue, "
                    "return status='perfect', feedback='perfect', error_type='none', and do not invent improvements."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Return strict JSON with these keys: status, original_text, corrected_text, feedback, "
                    "error_type, suggested_expression, grammar_analysis, interaction_analysis.\n"
                    "Rules:\n"
                    "1. If no correction is needed, set status to perfect, corrected_text to the original text, "
                    "suggested_expression to the original text, feedback to perfect, and error_type to none.\n"
                    "2. Do not suggest a replacement just because another phrase is possible.\n"
                    "3. Only set status to needs_correction when a replacement is truly needed.\n"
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
                    {
                        "role": "system",
                        "content": (
                            "你是一名英语口语教练。返回严格 JSON。"
                            "除 transcript 原文引用外，所有总结、建议、优点、改进点都用自然中文表达。"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ]
            )
            return json.loads(cls._strip_code_fence(content))
        except Exception:
            return cls._local_summary(messages, corrections, scenario)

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
        parsed.setdefault("status", "needs_correction")
        parsed.setdefault("suggested_expression", parsed["corrected_text"])
        parsed.setdefault("grammar_analysis", "No detailed grammar analysis provided.")
        parsed.setdefault("interaction_analysis", "No detailed interaction analysis provided.")
        if cls._correction_is_same_as_original(parsed, original_text):
            parsed["status"] = "perfect"
            parsed["error_type"] = "none"
            parsed["feedback"] = "perfect"
            parsed["corrected_text"] = original_text
            parsed["suggested_expression"] = original_text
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
            "status": "needs_correction" if grammar_issues else "perfect",
            "original_text": user_text,
            "corrected_text": corrected,
            "feedback": (
                " ".join(grammar_issues)
                if grammar_issues
                else "perfect"
            ),
            "error_type": "grammar" if grammar_issues else "none",
            "suggested_expression": corrected,
            "grammar_analysis": (
                " ".join(grammar_issues) if grammar_issues else "Grammar is mostly accurate."
            ),
            "interaction_analysis": interaction_analysis,
        }

    @staticmethod
    def _correction_is_same_as_original(parsed: Dict[str, Any], original_text: str) -> bool:
        corrected = str(parsed.get("corrected_text") or "").strip()
        suggested = str(parsed.get("suggested_expression") or "").strip()
        feedback = str(parsed.get("feedback") or "").strip().lower()
        error_type = str(parsed.get("error_type") or "").strip().lower()
        normalized_original = original_text.strip()
        return (
            corrected == normalized_original
            and (not suggested or suggested == normalized_original)
            and error_type in {"", "none", "no_error", "perfect"}
            and feedback in {"", "perfect", "no correction needed", "no errors found"}
        )

    @staticmethod
    def _context_text(context: List[Dict[str, str]]) -> str:
        if not context:
            return "No previous context."
        return "\n".join(f"{item.get('role')}: {item.get('content')}" for item in context[-10:])

    @staticmethod
    def _strip_code_fence(content: str) -> str:
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
            text = re.sub(r"\s*```$", "", text)
        return text.strip()

    @staticmethod
    def _local_summary(
        messages: List[Dict[str, Any]],
        corrections: List[Dict[str, Any]],
        scenario: str,
    ) -> Dict[str, Any]:
        scores = {"pronunciation": 0, "fluency": 0, "grammar": 0, "vocabulary": 0}
        scored_messages = [m.get("score") for m in messages if isinstance(m.get("score"), dict)]
        for key in scores:
            values = [Number for item in scored_messages if isinstance((Number := item.get(key)), (int, float))]
            scores[key] = round(sum(values) / len(values)) if values else 0

        user_turns = [m for m in messages if m.get("role") == "user"]
        assistant_turns = [m for m in messages if m.get("role") == "assistant"]
        compressed = "\n".join(
            f"{m.get('role')}: {m.get('content', '')}" for m in messages[-20:]
        )
        correction_items = corrections[-5:]

        return {
            "scores": scores,
            "strengths": [
                "能够完成当前场景下的基本对话。",
                "已积累可复盘的口语输入和系统反馈。",
            ],
            "improvements": [
                "补充更多具体信息，让回答更自然完整。",
                "复练纠错中的句子，优先修正高频语法和表达问题。",
                "继续保持稳定语速，提升发音清晰度和流利度。",
            ],
            "practice_plan": [
                "先朗读并改写本轮纠错句子。",
                "用同一场景再完成 3 到 5 轮更自然的追问对话。",
            ],
            "correction_overview": {
                "total_count": len(corrections),
                "items": correction_items,
            },
            "dialogue_overview": {
                "scenario": scenario,
                "turn_count": len(user_turns) + len(assistant_turns),
                "user_turn_count": len(user_turns),
                "assistant_turn_count": len(assistant_turns),
                "duration_minutes": 0,
                "compressed_content": compressed,
            },
        }

    @staticmethod
    def _summary_prompt(messages: List[Dict[str, Any]], corrections: List[Dict[str, Any]], scenario: str) -> str:
        transcript = "\n".join(f"{m.get('role')}: {m.get('content')}" for m in messages[-30:])
        correction_text = "\n".join(
            f"- {c.get('original_text')} -> {c.get('corrected_text')}: {c.get('feedback')}"
            for c in corrections[-30:]
        )
        return (
            "请基于这次英语口语练习生成中文课后总结，每一项值列出2-3条最重要的，只返回严格 JSON。\n"
            "必须包含这些 key: scores, strengths, improvements, "
            "practice_plan, correction_overview, dialogue_overview.\n"
            "写作要求：\n"
            "strengths 给 2 条优点，结合本轮实际表达。\n"
            "improvements 给 2-3 条改进点.\n"
            "practice_plan 给 2-3条可执行练习建议，从语法, 发音,词汇入手，给出练习建议：比如背哪些四六级单词、推荐观看的视频等等。\n"
            "correction_overview 根据correction_text生成纠错总结，不超过50个字。\n"
            "dialogue_overview 根据messages生成对话总结，不超过50个字。\n"
            f"Scenario: {scenario}\nTranscript:\n{transcript}\nCorrections:\n{correction_text}"
        )
