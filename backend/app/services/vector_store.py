from dataclasses import asdict
from difflib import SequenceMatcher
import re
from functools import lru_cache

from fastembed import TextEmbedding
from pydantic import BaseModel
from qdrant_client import QdrantClient, models

from app.core.config import settings
from app.services.chunker import build_all_chunks
from app.services.scope_service import UserScope


class SearchHit(BaseModel):
    """Retrieved chunk with hybrid relevance score and deep-link citation."""

    chunk_id: str
    score: float
    vector_score: float
    lexical_boost: float
    text: str
    scope_type: str
    company_id: str
    play_id: str | None = None
    user_id: str | None = None
    asset_id: str | None = None
    asset_type: str
    file_name: str
    locator: str
    citation: str
    raw_file: str | None = None


@lru_cache(maxsize=1)
def get_embedder() -> TextEmbedding:
    return TextEmbedding(model_name=settings.embed_model)


@lru_cache(maxsize=1)
def get_qdrant_client() -> QdrantClient:
    return QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)


def ensure_vector_index() -> int:
    """Create Qdrant collection and index all chunks once if empty."""
    client = get_qdrant_client()
    collection = settings.qdrant_collection

    if not client.collection_exists(collection):
        sample_vec = list(get_embedder().embed(["init"]))[0]
        client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(
                size=len(sample_vec),
                distance=models.Distance.COSINE,
            ),
        )
        for field in ("company_id", "scope_type", "play_id", "user_id", "asset_id"):
            client.create_payload_index(
                collection_name=collection,
                field_name=field,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    count = client.count(collection_name=collection, exact=True).count
    if count > 0:
        return count

    chunks = build_all_chunks()
    if not chunks:
        return 0

    vectors = [
        vec.tolist()
        for vec in get_embedder().embed([c.text for c in chunks], batch_size=16)
    ]
    points = [
        models.PointStruct(id=c.chunk_id, vector=vec, payload=asdict(c))
        for c, vec in zip(chunks, vectors)
    ]
    client.upsert(collection_name=collection, points=points, wait=True)
    return len(points)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{3,}", text.lower())


def _fuzzy_overlap_score(query: str, text: str) -> float:
    """Reward exact and near-spelling matches (e.g. 'Sentalink' -> 'Sentilink')."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return 0.0
    t_tokens = set(_tokenize(text))
    if not t_tokens:
        return 0.0

    matched = 0.0
    for qt in q_tokens:
        if qt in t_tokens:
            matched += 1.0
            continue
        best = max(SequenceMatcher(None, qt, tt).ratio() for tt in t_tokens)
        if best >= 0.80:
            matched += best * 0.85
    return matched / len(q_tokens)


def _build_scope_filter(scope: UserScope, source_mode: str = "all") -> models.Filter:
    """Build deterministic Qdrant filter enforcing company, assigned plays, and own user_id."""
    branch_filters: list[models.Condition] = []

    if source_mode in ("all", "knowledge") and scope.allowed_play_ids:
        branch_filters.append(
            models.Filter(
                must=[
                    models.FieldCondition(
                        key="scope_type", match=models.MatchValue(value="watch")
                    ),
                    models.FieldCondition(
                        key="play_id", match=models.MatchAny(any=scope.allowed_play_ids)
                    ),
                ]
            )
        )

    if source_mode in ("all", "history"):
        branch_filters.append(
            models.Filter(
                must=[
                    models.FieldCondition(
                        key="scope_type",
                        match=models.MatchAny(any=["submission", "feedback"]),
                    ),
                    models.FieldCondition(
                        key="user_id", match=models.MatchValue(value=scope.user_id)
                    ),
                ]
            )
        )

    if not branch_filters:
        # Impossible condition when user has zero assigned plays and knowledge-only search is requested
        branch_filters.append(
            models.FieldCondition(
                key="company_id", match=models.MatchValue(value="__NO_ACCESS__")
            )
        )

    return models.Filter(
        must=[
            models.FieldCondition(
                key="company_id", match=models.MatchValue(value=scope.company_id)
            )
        ],
        should=branch_filters,
    )


def search_scoped(
    query: str,
    scope: UserScope,
    source_mode: str = "all",
    top_k: int | None = None,
) -> list[SearchHit]:
    """Run pre-filtered Qdrant vector search + fuzzy lexical boost."""
    k = top_k or settings.top_k
    query_vec = list(get_embedder().embed([query]))[0].tolist()
    q_filter = _build_scope_filter(scope=scope, source_mode=source_mode)

    result = get_qdrant_client().query_points(
        collection_name=settings.qdrant_collection,
        query=query_vec,
        query_filter=q_filter,
        limit=max(k * 4, 20),
        with_payload=True,
    )

    hits: list[SearchHit] = []
    for pt in result.points:
        payload = pt.payload or {}
        text = payload.get("text", "")
        lex = _fuzzy_overlap_score(query, text)
        combined = float(pt.score) + 0.25 * lex
        hits.append(
            SearchHit(
                chunk_id=str(pt.id),
                score=round(combined, 4),
                vector_score=round(float(pt.score), 4),
                lexical_boost=round(lex, 4),
                text=text,
                scope_type=payload.get("scope_type", ""),
                company_id=payload.get("company_id", ""),
                play_id=payload.get("play_id"),
                user_id=payload.get("user_id"),
                asset_id=payload.get("asset_id"),
                asset_type=payload.get("asset_type", ""),
                file_name=payload.get("file_name", ""),
                locator=payload.get("locator", ""),
                citation=payload.get("citation", ""),
                raw_file=payload.get("raw_file"),
            )
        )

    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:k]
