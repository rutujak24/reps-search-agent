from contextlib import asynccontextmanager
from fastapi import FastAPI, Query

from app.db.connection import get_conn
from app.db.seed import seed_database
from app.services.scope_service import UserScope, get_user_scope


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_database()
    yield


app = FastAPI(
    title="Reps Knowledge-to-Action Search Engine",
    version="0.1.0",
    lifespan=lifespan,
)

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


@app.get("/health")
def health_check():
    counts: dict[str, int] = {}
    with get_conn() as conn:
        with conn.cursor() as cur:
            for table in TABLES:
                cur.execute(f"SELECT COUNT(*) AS cnt FROM {table}")
                counts[table] = cur.fetchone()["cnt"]
    return {"status": "ok", "tables": counts}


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
