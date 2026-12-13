from fastapi import HTTPException
from pydantic import BaseModel

from app.db.connection import get_conn


class AssignedPlay(BaseModel):
    id: str
    title: str
    status: str


class UserScope(BaseModel):
    """Deterministic multi-tenant permission envelope for a single user."""

    company_id: str
    company_name: str = ""
    user_id: str
    username: str
    display_name: str
    role: str
    segment: str
    assigned_plays: list[AssignedPlay]
    allowed_play_ids: list[str]
    allowed_watch_asset_ids: list[str]
    allowed_submission_ids: list[str]
    allowed_submission_asset_ids: list[str]


def get_user_scope(company_id: str, user_id: str) -> UserScope:
    """Resolve the exact Plays, Watch Assets, and Personal Submissions visible to user_id."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role, u.segment,
                       u.is_active, u.company_id, c.name AS company_name
                FROM users u
                JOIN companies c ON c.id = u.company_id
                WHERE u.id = %s AND u.company_id = %s
                """,
                (user_id, company_id),
            )
            user = cur.fetchone()
            if not user:
                raise HTTPException(
                    status_code=404,
                    detail="User not found in the specified company.",
                )

            cur.execute(
                """
                SELECT p.id, p.title, pa.status
                FROM play_assignments pa
                JOIN plays p ON p.id = pa.play_id
                WHERE pa.user_id = %s
                  AND p.company_id = %s
                  AND p.is_active = TRUE
                ORDER BY p.id
                """,
                (user_id, company_id),
            )
            play_rows = cur.fetchall()
            assigned_plays = [AssignedPlay(**row) for row in play_rows]
            allowed_play_ids = [row["id"] for row in play_rows]

            allowed_watch_asset_ids: list[str] = []
            if allowed_play_ids:
                cur.execute(
                    """
                    SELECT DISTINCT r.asset_id
                    FROM reps r
                    WHERE r.company_id = %s
                      AND r.play_id = ANY(%s)
                      AND r.prompt_type = 'watch'
                      AND r.asset_id IS NOT NULL
                    ORDER BY r.asset_id
                    """,
                    (company_id, allowed_play_ids),
                )
                allowed_watch_asset_ids = [row["asset_id"] for row in cur.fetchall()]

            cur.execute(
                """
                SELECT id, asset_id
                FROM submissions
                WHERE user_id = %s AND company_id = %s
                ORDER BY id
                """,
                (user_id, company_id),
            )
            sub_rows = cur.fetchall()
            allowed_submission_ids = [row["id"] for row in sub_rows]
            allowed_submission_asset_ids = sorted({row["asset_id"] for row in sub_rows})

    return UserScope(
        company_id=user["company_id"],
        company_name=user["company_name"],
        user_id=user["id"],
        username=user["username"],
        display_name=user["display_name"],
        role=user["role"],
        segment=user["segment"],
        assigned_plays=assigned_plays,
        allowed_play_ids=allowed_play_ids,
        allowed_watch_asset_ids=allowed_watch_asset_ids,
        allowed_submission_ids=allowed_submission_ids,
        allowed_submission_asset_ids=allowed_submission_asset_ids,
    )
