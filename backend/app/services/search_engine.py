from collections.abc import AsyncIterator
import json
import re

from app.core.config import settings
from app.core.guardrails import (
    GENERAL_SALES_DISCLAIMER,
    GENERAL_SALES_SYSTEM_PROMPT,
    GROUNDED_ANSWER_PROMPT,
    INTENT_ROUTER_PROMPT,
    NOT_FOUND_SENTINEL,
    OUT_OF_SCOPE_RESPONSE,
    PROPRIETARY_NOT_FOUND_RESPONSE,
)
from app.services.llm_client import generate_json, stream_text
from app.services.scope_service import UserScope, get_user_scope
from app.services.vector_store import SearchHit, search_scoped

VALID_INTENTS = {
    "OUT_OF_SCOPE",
    "GENERAL_SALES",
    "HISTORY_SEARCH",
    "HYBRID_SEARCH",
    "KNOWLEDGE_SEARCH",
}


async def classify_intent(query: str) -> tuple[str, str]:
    """Classify query intent using the LLM router (no brittle regex)."""
    result = await generate_json(
        system_prompt=INTENT_ROUTER_PROMPT,
        user_prompt=f"Query: {query}",
    )
    intent = str(result.get("intent", "KNOWLEDGE_SEARCH")).upper().strip()
    if intent not in VALID_INTENTS:
        intent = "KNOWLEDGE_SEARCH"
    reason = str(result.get("reason", ""))
    return intent, reason


def _source_mode_for_intent(intent: str) -> str:
    if intent == "HISTORY_SEARCH":
        return "history"
    if intent == "KNOWLEDGE_SEARCH":
        return "knowledge"
    return "all"


def _format_context(hits: list[SearchHit]) -> str:
    blocks = []
    for idx, h in enumerate(hits, start=1):
        blocks.append(
            f"[Chunk {idx}] Citation: {h.citation} | Type: {h.scope_type} | Score: {h.score}\n{h.text}"
        )
    return "\n\n---\n\n".join(blocks)


def _extract_cited_items(answer: str, hits: list[SearchHit]) -> list[dict]:
    """Match citations actually referenced in the answer (or top hits if grounded)."""
    cited: list[dict] = []
    seen: set[str] = set()
    for h in hits:
        if h.citation in answer and h.citation not in seen:
            seen.add(h.citation)
            cited.append(
                {
                    "citation": h.citation,
                    "file_name": h.file_name,
                    "locator": h.locator,
                    "asset_type": h.asset_type,
                    "scope_type": h.scope_type,
                    "raw_file": h.raw_file,
                }
            )
    if not cited and hits:
        # Check if answer mentions a file name without exact brackets
        for h in hits:
            if h.file_name in answer and h.citation not in seen:
                seen.add(h.citation)
                cited.append(
                    {
                        "citation": h.citation,
                        "file_name": h.file_name,
                        "locator": h.locator,
                        "asset_type": h.asset_type,
                        "scope_type": h.scope_type,
                        "raw_file": h.raw_file,
                    }
                )
    return cited


def _sse_event(event_name: str, data: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


async def stream_search_events(
    company_id: str,
    user_id: str,
    query: str,
) -> AsyncIterator[str]:
    """Run deterministic scoping -> intent routing -> retrieval -> guarded streaming."""
    scope: UserScope = get_user_scope(company_id=company_id, user_id=user_id)
    intent, reason = await classify_intent(query)
    source_mode = _source_mode_for_intent(intent)

    if intent == "OUT_OF_SCOPE":
        yield _sse_event(
            "trace",
            {
                "intent": intent,
                "reason": reason,
                "tier": "TIER_1_OUT_OF_SCOPE",
                "source_mode": "none",
                "scope": {
                    "company_id": scope.company_id,
                    "user_id": scope.user_id,
                    "username": scope.username,
                    "assigned_play_ids": scope.allowed_play_ids,
                    "allowed_submission_ids": scope.allowed_submission_ids,
                },
                "retrieved_chunks": [],
            },
        )
        yield _sse_event("token", {"text": OUT_OF_SCOPE_RESPONSE})
        yield _sse_event(
            "done",
            {
                "answer": OUT_OF_SCOPE_RESPONSE,
                "citations": [],
                "tier": "TIER_1_OUT_OF_SCOPE",
                "intent": intent,
            },
        )
        return

    hits = search_scoped(query=query, scope=scope, source_mode=source_mode)
    relevant_hits = [h for h in hits if h.score >= settings.min_relevance_score]

    trace_chunks = [
        {
            "citation": h.citation,
            "score": h.score,
            "scope_type": h.scope_type,
            "play_id": h.play_id,
            "file_name": h.file_name,
            "locator": h.locator,
            "snippet": h.text[:180],
        }
        for h in hits
    ]

    if intent == "GENERAL_SALES":
        # Check if company materials happen to cover it well; otherwise Tier 2 fallback
        if relevant_hits and relevant_hits[0].score >= 0.65:
            tier = "GROUNDED"
        else:
            tier = "TIER_2_GENERAL_FALLBACK"
            yield _sse_event(
                "trace",
                {
                    "intent": intent,
                    "reason": reason,
                    "tier": tier,
                    "source_mode": source_mode,
                    "scope": {
                        "company_id": scope.company_id,
                        "user_id": scope.user_id,
                        "username": scope.username,
                        "assigned_play_ids": scope.allowed_play_ids,
                        "allowed_submission_ids": scope.allowed_submission_ids,
                    },
                    "retrieved_chunks": trace_chunks,
                },
            )
            full_answer = []
            async for tok in stream_text(
                system_prompt=GENERAL_SALES_SYSTEM_PROMPT,
                user_prompt=query,
            ):
                full_answer.append(tok)
                yield _sse_event("token", {"text": tok})
            disclaimer_block = f"\n\n{GENERAL_SALES_DISCLAIMER}"
            full_answer.append(disclaimer_block)
            yield _sse_event("token", {"text": disclaimer_block})
            yield _sse_event(
                "done",
                {
                    "answer": "".join(full_answer).strip(),
                    "citations": [],
                    "tier": tier,
                    "intent": intent,
                },
            )
            return

    if not relevant_hits:
        yield _sse_event(
            "trace",
            {
                "intent": intent,
                "reason": reason,
                "tier": "TIER_3_NOT_FOUND",
                "source_mode": source_mode,
                "scope": {
                    "company_id": scope.company_id,
                    "user_id": scope.user_id,
                    "username": scope.username,
                    "assigned_play_ids": scope.allowed_play_ids,
                    "allowed_submission_ids": scope.allowed_submission_ids,
                },
                "retrieved_chunks": trace_chunks,
            },
        )
        yield _sse_event("token", {"text": PROPRIETARY_NOT_FOUND_RESPONSE})
        yield _sse_event(
            "done",
            {
                "answer": PROPRIETARY_NOT_FOUND_RESPONSE,
                "citations": [],
                "tier": "TIER_3_NOT_FOUND",
                "intent": intent,
            },
        )
        return

    yield _sse_event(
        "trace",
        {
            "intent": intent,
            "reason": reason,
            "tier": "GROUNDED",
            "source_mode": source_mode,
            "scope": {
                "company_id": scope.company_id,
                "user_id": scope.user_id,
                "username": scope.username,
                "assigned_play_ids": scope.allowed_play_ids,
                "allowed_submission_ids": scope.allowed_submission_ids,
            },
            "retrieved_chunks": trace_chunks,
        },
    )

    user_prompt = (
        f"User Question: {query}\n"
        f"Current User: {scope.display_name} ({scope.username})\n"
        f"Current Company: {scope.company_name} ({scope.company_id})\n\n"
        f"CONTEXT:\n{_format_context(relevant_hits)}"
    )

    # Buffer brief prefix so __NOT_FOUND__ never leaks to stream before Tier 3 mapping
    prefix_buf = ""
    streaming_started = False
    chunks_out: list[str] = []

    async for tok in stream_text(
        system_prompt=GROUNDED_ANSWER_PROMPT,
        user_prompt=user_prompt,
    ):
        if not streaming_started:
            prefix_buf += tok
            stripped = prefix_buf.lstrip()
            if len(stripped) < len(NOT_FOUND_SENTINEL) and NOT_FOUND_SENTINEL.startswith(stripped):
                continue
            if stripped.startswith(NOT_FOUND_SENTINEL):
                yield _sse_event("token", {"text": PROPRIETARY_NOT_FOUND_RESPONSE})
                yield _sse_event(
                    "done",
                    {
                        "answer": PROPRIETARY_NOT_FOUND_RESPONSE,
                        "citations": [],
                        "tier": "TIER_3_NOT_FOUND",
                        "intent": intent,
                    },
                )
                return
            streaming_started = True
            chunks_out.append(prefix_buf)
            yield _sse_event("token", {"text": prefix_buf})
        else:
            chunks_out.append(tok)
            yield _sse_event("token", {"text": tok})

    if not streaming_started:
        stripped = prefix_buf.strip()
        if not stripped or NOT_FOUND_SENTINEL in stripped:
            yield _sse_event("token", {"text": PROPRIETARY_NOT_FOUND_RESPONSE})
            yield _sse_event(
                "done",
                {
                    "answer": PROPRIETARY_NOT_FOUND_RESPONSE,
                    "citations": [],
                    "tier": "TIER_3_NOT_FOUND",
                    "intent": intent,
                },
            )
            return
        chunks_out.append(prefix_buf)
        yield _sse_event("token", {"text": prefix_buf})

    final_answer = re.sub(r"\s+\n", "\n", "".join(chunks_out)).strip()
    citations = _extract_cited_items(final_answer, relevant_hits)
    yield _sse_event(
        "done",
        {
            "answer": final_answer,
            "citations": citations,
            "tier": "GROUNDED",
            "intent": intent,
        },
    )


async def run_search(company_id: str, user_id: str, query: str) -> dict:
    """Non-streaming wrapper collecting trace + final payload from the SSE generator."""
    trace = {}
    done = {}
    async for raw_evt in stream_search_events(company_id=company_id, user_id=user_id, query=query):
        lines = raw_evt.strip().split("\n")
        evt_type = lines[0].replace("event: ", "", 1)
        payload = json.loads(lines[1].replace("data: ", "", 1))
        if evt_type == "trace":
            trace = payload
        elif evt_type == "done":
            done = payload
    return {"trace": trace, **done}
