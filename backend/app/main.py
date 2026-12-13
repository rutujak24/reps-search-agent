from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.core.config import settings
from app.db.connection import get_conn
from app.db.seed import seed_database
from app.services.scope_service import UserScope, get_user_scope
from app.services.search_engine import run_search, stream_search_events
from app.services.vector_store import SearchHit, ensure_vector_index, get_qdrant_client, search_scoped


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_database()
    ensure_vector_index()
    yield


app = FastAPI(
    title="Reps Knowledge-to-Action Search Engine",
    version="0.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

raw_assets_dir = Path(settings.data_dir) / "raw_assets"
if raw_assets_dir.exists():
    app.mount("/raw_assets", StaticFiles(directory=str(raw_assets_dir)), name="raw_assets")

TABLES = (
    "companies",
    "users",
    "plays",
    "play_assignments",
    "reps",
    "assets",
    "submissions",
    "feedback",
)


class RetrieveRequest(BaseModel):
    company_id: str
    user_id: str
    query: str
    source_mode: Literal["all", "knowledge", "history"] = "all"
    top_k: int | None = None


class RetrieveResponse(BaseModel):
    scope: UserScope
    hits: list[SearchHit]


class SearchRequest(BaseModel):
    company_id: str
    user_id: str
    query: str


@app.get("/health")
def health_check():
    counts: dict[str, int] = {}
    with get_conn() as conn:
        with conn.cursor() as cur:
            for table in TABLES:
                cur.execute(f"SELECT COUNT(*) AS cnt FROM {table}")
                counts[table] = cur.fetchone()["cnt"]
    qdrant_points = get_qdrant_client().count(
        collection_name=settings.qdrant_collection, exact=True
    ).count
    return {"status": "ok", "tables": counts, "qdrant_points": qdrant_points}


@app.get("/api/companies")
def list_companies():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, description FROM companies ORDER BY id")
            return {"companies": cur.fetchall()}


@app.get("/api/companies/{company_id}/users")
def list_company_users(
    company_id: str,
    active_only: bool = Query(default=True),
):
    with get_conn() as conn:
        with conn.cursor() as cur:
            if active_only:
                cur.execute(
                    """
                    SELECT id, username, display_name, role, segment, is_active, company_id
                    FROM users
                    WHERE company_id = %s AND is_active = TRUE
                    ORDER BY display_name
                    """,
                    (company_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, username, display_name, role, segment, is_active, company_id
                    FROM users
                    WHERE company_id = %s
                    ORDER BY display_name
                    """,
                    (company_id,),
                )
            return {"users": cur.fetchall()}


@app.get(
    "/api/companies/{company_id}/users/{user_id}/scope",
    response_model=UserScope,
)
def read_user_scope(company_id: str, user_id: str):
    return get_user_scope(company_id=company_id, user_id=user_id)


@app.post("/api/search/retrieve", response_model=RetrieveResponse)
def retrieve_scoped_chunks(req: RetrieveRequest):
    scope = get_user_scope(company_id=req.company_id, user_id=req.user_id)
    hits = search_scoped(
        query=req.query,
        scope=scope,
        source_mode=req.source_mode,
        top_k=req.top_k,
    )
    return RetrieveResponse(scope=scope, hits=hits)


@app.post("/api/search")
async def search_json(req: SearchRequest):
    return await run_search(
        company_id=req.company_id,
        user_id=req.user_id,
        query=req.query,
    )


@app.post("/api/search/stream")
async def search_stream(req: SearchRequest):
    return StreamingResponse(
        stream_search_events(
            company_id=req.company_id,
            user_id=req.user_id,
            query=req.query,
        ),
        media_type="text/event-stream",
    )


if settings.frontend_dir and Path(settings.frontend_dir).exists():
    app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
