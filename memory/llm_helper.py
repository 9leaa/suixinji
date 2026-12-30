"""Optional OpenAI-compatible LLM helper for query decomposition, CRAG answerability verification, grounded QA, and judging.

Completely opt-in (inactive unless `MEMORY_LLM_API_KEY` or `MEMORY_PROVIDER_JSON` is provided),
so offline unit tests stay 100% deterministic with zero network dependency.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any, Callable
from urllib import request as urllib_request

from memory.semantic_embedder import _load_provider_json


async def _request_json(url, payload, headers, timeout):
    """Enforce one wall-clock deadline even when the provider sends keepalives."""
    import httpx

    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await asyncio.wait_for(client.post(url, content=payload, headers=headers), timeout)
        response.raise_for_status()
        return response.json()


class LLMHelper:
    """Lightweight OpenAI-compatible Chat Completions client (works with DashScope / Qwen / OpenAI)."""

    def __init__(
        self,
        *,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        provider_json: str | None = None,
        timeout_seconds: float = 75.0,
    ) -> None:
        cfg = _load_provider_json(provider_json)
        self.api_base = (api_base or os.getenv("MEMORY_LLM_BASE_URL") or cfg.get("openai_base_url") or "").strip().rstrip("/")
        self.api_key = (api_key or os.getenv("MEMORY_LLM_API_KEY") or cfg.get("openai_api_key") or "").strip()
        self.model = (model or os.getenv("MEMORY_LLM_MODEL") or cfg.get("llm_model") or "qwen3.8-flash").strip()
        self.timeout_seconds = float(timeout_seconds)

    @property
    def enabled(self) -> bool:
        return bool(self.api_base and self.api_key and self.model)

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        model: str | None = None,
        retries: int = 4,
        json_object: bool = False,
        response_schema: dict[str, Any] | None = None,
        on_usage: Callable[[dict[str, Any]], None] | None = None,
    ) -> str:
        if not self.enabled:
            return ""
        options = {}
        if json_object or response_schema is not None:
            from core.config import ChatConfig
            from core.llm_client import _structured_json_completion_options

            config = ChatConfig(None, self.api_base, model or self.model, int(self.timeout_seconds), retries)
            options = _structured_json_completion_options(config, response_schema)
            # The HTTP request uses the SDK extra_body fields at the top level.
            options.update(options.pop("extra_body", {}))
            options.setdefault("response_format", {"type": "json_object"})
        payload = json.dumps(
            {
                "model": model or self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                **options,
            }
        ).encode("utf-8")
        url = f"{self.api_base}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(retries + 1):
            try:
                if options:
                    data = asyncio.run(_request_json(url, payload, headers, self.timeout_seconds))
                else:
                    req = urllib_request.Request(url, data=payload, headers=headers, method="POST")
                    with urllib_request.urlopen(req, timeout=self.timeout_seconds) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                content = str(data["choices"][0]["message"]["content"] or "").strip()
            except Exception as exc:
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                elif options:
                    if isinstance(exc, TimeoutError):
                        raise TimeoutError("model request timed out") from None
                    raise RuntimeError(f"model request failed: {type(exc).__name__}") from None
            else:
                if on_usage is not None and data.get("usage"):
                    on_usage(data["usage"])
                return content
        return ""

    def decompose_query(self, question: str, *, model: str | None = None) -> list[str]:
        """Decompose multi-hop / multi-aspect / comparison queries into 2-3 focused search sub-queries."""
        if not self.enabled:
            return []
        prompt = (
            "If the following question requires finding multiple separate facts, events, entities, or comparing/counting across sessions, "
            "output a JSON array of 2 to 3 concise search queries covering each sub-aspect. "
            "If it is a simple single-fact question, output an empty JSON array [].\n"
            f"Question: {question}\nJSON array only:"
        )
        try:
            raw = self.chat(
                [
                    {"role": "system", "content": "You output only valid JSON arrays of short search queries."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_tokens=160,
                model=model or "qwen3.8-flash",
            )
            m = re.search(r"\[.*\]", raw, flags=re.DOTALL)
            if m:
                arr = json.loads(m.group(0))
                return [str(x).strip() for x in arr if str(x).strip()][:3]
        except Exception:
            pass
        return []

    def verify_evidence_answerable(
        self,
        question: str,
        evidence_blocks: list[str],
        *,
        model: str | None = None,
    ) -> dict[str, Any]:
        """CRAG / Self-RAG Grounded Answerability Verification Gate.

        Distinguishes topical overlap (e.g., mentioning a restaurant) from true answerability
        (e.g., actually stating the private room number), while recognizing valid semantic paraphrases.
        """
        if not self.enabled or not evidence_blocks:
            return {"answerable": bool(evidence_blocks), "reason": "no_evidence"}
        joined = "\n".join(f"[{i}] {blk[:400]}" for i, blk in enumerate(evidence_blocks[:10], start=1))
        prompt = (
            "You are a strict evidence-grounding gate for a personal memory system.\n"
            "Decide whether the retrieved memory excerpts ACTUALLY contain enough concrete information to answer the user's specific question.\n"
            "Rules:\n"
            "1. Recognize valid synonyms and paraphrases (e.g. '履历'=='简历', '动车'=='高铁', '模块去除对照'=='消融实验'). If the meaning matches and the answer is present, mark answerable=true.\n"
            "2. If the excerpts only share the same topic/event/person, but the SPECIFIC asked attribute, number, room/location, contact, or detail is NOT mentioned, mark answerable=false.\n"
            "3. If the question asks about Person A doing X, but the excerpts only show Person B doing X, mark answerable=false.\n"
            'Return strictly JSON: {"answerable": true/false, "reason": "one short sentence in Chinese"}.\n\n'
            f"Question: {question}\n\nRetrieved Evidence:\n{joined}\n"
        )
        try:
            raw = self.chat(
                [{"role": "system", "content": "Output valid JSON only."}, {"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=140,
                model=model or "qwen3.8-flash",
            )
            m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                return {"answerable": bool(parsed.get("answerable")), "reason": str(parsed.get("reason") or "")}
        except Exception:
            pass
        return {"answerable": True, "reason": "verifier_fallback"}

    def answer_grounded(
        self,
        question: str,
        evidence_blocks: list[str],
        *,
        question_date: str = "",
        language: str = "auto",
        model: str | None = None,
    ) -> dict[str, Any]:
        """Generate a concise, entity-verified, chronologically grounded answer or explicit abstention."""
        if not self.enabled:
            return {"answer": "", "abstained": not evidence_blocks, "used_llm": False}
        if not evidence_blocks:
            msg = (
                "当前记忆库中未找到足够证据回答该问题。"
                if language == "zh"
                else "I don't have enough information in memory to answer this."
            )
            return {"answer": msg, "abstained": True, "used_llm": False}

        joined = "\n\n".join(f"[{i}] {blk}" for i, blk in enumerate(evidence_blocks, start=1))
        date_line = f"Current reference date/time: {question_date}\n" if question_date else ""
        sys_prompt = (
            "You are a world-class personal long-term memory assistant. Answer ONLY using the chronologically ordered memory excerpts below.\n"
            "Strict Reasoning Rules:\n"
            "1. ENTITY & SPEAKER ATTRIBUTION: Verify WHO said/did each thing. If asked about Person A and only Person B did it, reply 'FINAL ANSWER: ABSTAIN: ...'.\n"
            "2. TEMPORAL ARITHMETIC: Convert every relative time ('yesterday', 'last week', '2 days ago', 'next month') into exact calendar dates/intervals using that excerpt's [Date: ...] header and the current reference date.\n"
            "3. KNOWLEDGE UPDATES: Excerpts are in chronological order. Newer statements supersede older ones for current state unless history is requested.\n"
            "4. MULTI-SESSION & MULTI-HOP AGGREGATION: For 'how many', 'total', 'list all', 'what activities', carefully scan EVERY excerpt and list EVERY matching item/event with its date before summing or combining.\n"
            "5. PERSONALIZED PREFERENCES: If the question asks for a recommendation, tip, plan, or advice, explicitly recall the user's relevant preferences/constraints from the excerpts and give a tailored, helpful response respecting them.\n"
            "6. ABSTENTION: If the specific asked detail is genuinely absent from all excerpts (or belongs to the wrong person), output 'FINAL ANSWER: ABSTAIN: <1-sentence reason>'.\n"
            "7. OUTPUT FORMAT:\n"
            "   Brief Reasoning: <2-4 concise bullet lines listing exact dated evidence / counts / entity checks>\n"
            "   FINAL ANSWER: <direct, complete final answer or 'ABSTAIN: ...'>"
        )
        user_prompt = f"{date_line}Memory Excerpts (chronological order):\n{joined}\n\nQuestion: {question}"
        raw = self.chat(
            [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.0,
            max_tokens=560,
            model=model or self.model,
        )
        m_final = re.search(r"FINAL\s*ANSWER\s*:\s*(.*)", raw, flags=re.IGNORECASE | re.DOTALL)
        extracted = m_final.group(1).strip() if m_final else raw.strip()
        abstained = extracted.upper().startswith("ABSTAIN:")
        clean = re.sub(r"^ABSTAIN:\s*", "", extracted, flags=re.IGNORECASE).strip()
        return {"answer": clean or extracted or raw, "abstained": abstained, "used_llm": True}

    def judge_answer(
        self,
        question: str,
        gold_answer: str,
        hypothesis: str,
        *,
        question_type: str = "",
        model: str | None = None,
    ) -> dict[str, Any]:
        """Standard LongMemEval / LoCoMo LLM-as-a-Judge correctness grading (returns binary correct + reason)."""
        if not self.enabled:
            return {"correct": False, "reason": "LLM disabled"}
        extra = ""
        if "abstention" in question_type or "_abs" in question_type:
            extra = "This is an abstention question: mark correct=true ONLY if the model identifies that the information is missing/unmentioned and does not fabricate an answer."
        elif "temporal" in question_type:
            extra = "Do not penalize minor phrasing differences (e.g., 'May 7, 2023' vs '7 May 2023') or off-by-one rounding if the temporal fact matches."
        elif "preference" in question_type:
            extra = (
                "Mark correct=true if the hypothesis accurately captures the user's stated preference/rubric described in the gold answer."
            )
        prompt = (
            "I will give you a question, a reference gold answer, and a model's predicted response. "
            "Judge whether the predicted response is factually correct and contains the key information from the gold answer.\n"
            f"{extra}\n"
            'Respond strictly in JSON: {"correct": true/false, "reason": "one short sentence"}.\n\n'
            f"Question: {question}\n"
            f"Gold Answer: {gold_answer}\n"
            f"Predicted Response: {hypothesis}\n"
        )
        raw = self.chat(
            [{"role": "system", "content": "You are a strict, impartial benchmark evaluator."}, {"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=160,
            model=model or "qwen3.8-flash",
        )
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if m:
            try:
                parsed = json.loads(m.group(0))
                return {"correct": bool(parsed.get("correct")), "reason": str(parsed.get("reason") or "")}
            except Exception:
                pass
        ok = raw.strip().lower().startswith("yes") or '"correct": true' in raw.lower()
        return {"correct": ok, "reason": raw[:120]}
