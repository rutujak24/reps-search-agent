import asyncio
import json
import re
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
RETRYABLE_STATUSES = {429, 500, 502, 503}
RETRY_DELAYS = (3, 6, 10, 15)


async def generate_json(system_prompt: str, user_prompt: str) -> dict:
    """Run a non-streaming deterministic JSON completion with 429 retry."""
    if settings.llm_provider == "openai":
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.openai_chat_model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            for attempt in range(4):
                resp = await client.post(OPENAI_CHAT_URL, headers=headers, json=payload)
                if resp.status_code in RETRYABLE_STATUSES and attempt < 3:
                    await asyncio.sleep(2 ** (attempt + 1))
                    continue
                resp.raise_for_status()
                return json.loads(resp.json()["choices"][0]["message"]["content"])

    url = f"{GEMINI_BASE_URL}/{settings.gemini_chat_model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "X-goog-api-key": settings.gemini_api_key,
    }
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                resp = await client.post(url, headers=headers, json=payload)
            except httpx.TransportError:
                if attempt < len(RETRY_DELAYS):
                    await asyncio.sleep(RETRY_DELAYS[attempt])
                    continue
                raise
            if resp.status_code in RETRYABLE_STATUSES and attempt < len(RETRY_DELAYS):
                await asyncio.sleep(RETRY_DELAYS[attempt])
                continue
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                match = re.search(r'"intent"\s*:\s*"([A-Z_]+)"', text)
                return {
                    "intent": match.group(1) if match else "KNOWLEDGE_SEARCH",
                    "reason": "parsed-fallback",
                }
    raise RuntimeError("LLM generate_json failed after retries")


async def stream_text(system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
    """Stream text chunks token-by-token from Gemini or OpenAI with 429 retry."""
    if settings.llm_provider == "openai":
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.openai_chat_model,
            "temperature": 0.0,
            "stream": True,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            for attempt in range(4):
                async with client.stream(
                    "POST", OPENAI_CHAT_URL, headers=headers, json=payload
                ) as resp:
                    if resp.status_code in RETRYABLE_STATUSES and attempt < 3:
                        await asyncio.sleep(2 ** (attempt + 1))
                        continue
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            break
                        chunk = json.loads(raw)
                        delta = chunk["choices"][0]["delta"].get("content")
                        if delta:
                            yield delta
                    return
        return

    url = f"{GEMINI_BASE_URL}/{settings.gemini_chat_model}:streamGenerateContent?alt=sse"
    headers = {
        "Content-Type": "application/json",
        "X-goog-api-key": settings.gemini_api_key,
    }
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        for attempt in range(len(RETRY_DELAYS) + 1):
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code in RETRYABLE_STATUSES and attempt < len(RETRY_DELAYS):
                    await asyncio.sleep(RETRY_DELAYS[attempt])
                    continue
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if not raw:
                        continue
                    data = json.loads(raw)
                    candidates = data.get("candidates") or []
                    if not candidates:
                        continue
                    parts = candidates[0].get("content", {}).get("parts") or []
                    for part in parts:
                        text = part.get("text")
                        if text:
                            yield text
                return
