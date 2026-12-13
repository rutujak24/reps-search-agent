import csv
import json
import zipfile
from pathlib import Path

from app.core.config import settings
from app.db.connection import get_conn

PREFIX = "BigSpring_takehome_data - "


def _parse_bool(value: str) -> bool:
    return value.strip().upper() == "TRUE"


def _null_if_empty(value: str) -> str | None:
    stripped = value.strip()
    return stripped if stripped else None


def _read_csv(db_dir: Path, suffix: str) -> list[dict[str, str]]:
    with (db_dir / f"{PREFIX}{suffix}").open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _ensure_data_extracted() -> Path:
    data_root = Path(settings.data_dir)
    db_dir = data_root / "database"
    if not db_dir.exists() and Path(settings.seed_zip_path).exists():
        data_root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(settings.seed_zip_path, "r") as zf:
            zf.extractall(data_root)
    return db_dir


def seed_database() -> None:
    schema_path = Path(__file__).parent / "schema.sql"
    db_dir = _ensure_data_extracted()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(schema_path.read_text(encoding="utf-8"))

            with (db_dir / f"{PREFIX}comapny.json").open("r", encoding="utf-8") as fh:
                companies = json.load(fh)["companies"]
            cur.executemany(
                """
                INSERT INTO companies (id, name, description)
                VALUES (%(id)s, %(name)s, %(description)s)
                ON CONFLICT (id) DO NOTHING
                """,
                companies,
            )

            users = [
                {
                    **row,
                    "is_active": _parse_bool(row["is_active"]),
                }
                for row in _read_csv(db_dir, "users.csv")
            ]
            cur.executemany(
                """
                INSERT INTO users (id, username, display_name, role, segment, created_at, is_active, company_id)
                VALUES (%(id)s, %(username)s, %(display_name)s, %(role)s, %(segment)s, %(created_at)s, %(is_active)s, %(company_id)s)
                ON CONFLICT (id) DO NOTHING
                """,
                users,
            )

            plays = [
                {
                    **row,
                    "is_active": _parse_bool(row["is_active"]),
                }
                for row in _read_csv(db_dir, "play.csv")
            ]
            cur.executemany(
                """
                INSERT INTO plays (id, company_id, title, description, created_at, is_active)
                VALUES (%(id)s, %(company_id)s, %(title)s, %(description)s, %(created_at)s, %(is_active)s)
                ON CONFLICT (id) DO NOTHING
                """,
                plays,
            )

            assets = _read_csv(db_dir, "asset.csv")
            cur.executemany(
                """
                INSERT INTO assets (id, type, file_name, created_at, company_id)
                VALUES (%(id)s, %(type)s, %(file_name)s, %(created_at)s, %(company_id)s)
                ON CONFLICT (id) DO NOTHING
                """,
                assets,
            )

            assignments = [
                {
                    **row,
                    "completed_at": _null_if_empty(row["completed_at"]),
                }
                for row in _read_csv(db_dir, "play_assignment.csv")
            ]
            cur.executemany(
                """
                INSERT INTO play_assignments (id, user_id, play_id, assigned_date, status, completed_at)
                VALUES (%(id)s, %(user_id)s, %(play_id)s, %(assigned_date)s, %(status)s, %(completed_at)s)
                ON CONFLICT (id) DO NOTHING
                """,
                assignments,
            )

            reps = [
                {
                    **row,
                    "asset_id": _null_if_empty(row["asset_id"]),
                }
                for row in _read_csv(db_dir, "rep.csv")
            ]
            cur.executemany(
                """
                INSERT INTO reps (id, prompt_text, prompt_title, prompt_type, play_id, company_id, asset_id, created_at)
                VALUES (%(id)s, %(prompt_text)s, %(prompt_title)s, %(prompt_type)s, %(play_id)s, %(company_id)s, %(asset_id)s, %(created_at)s)
                ON CONFLICT (id) DO NOTHING
                """,
                reps,
            )

            submissions = _read_csv(db_dir, "submission.csv")
            cur.executemany(
                """
                INSERT INTO submissions (id, user_id, rep_id, submitted_at, submission_type, asset_id, company_id)
                VALUES (%(id)s, %(user_id)s, %(rep_id)s, %(submitted_at)s, %(submission_type)s, %(asset_id)s, %(company_id)s)
                ON CONFLICT (id) DO NOTHING
                """,
                submissions,
            )

            feedback = [
                {
                    **row,
                    "score": int(row["score"]),
                }
                for row in _read_csv(db_dir, "feedback.csv")
            ]
            cur.executemany(
                """
                INSERT INTO feedback (id, submission_id, company_id, score, text, created_at)
                VALUES (%(id)s, %(submission_id)s, %(company_id)s, %(score)s, %(text)s, %(created_at)s)
                ON CONFLICT (id) DO NOTHING
                """,
                feedback,
            )

        conn.commit()
