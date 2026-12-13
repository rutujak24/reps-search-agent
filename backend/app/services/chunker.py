import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.db.connection import get_conn


@dataclass
class ChunkRecord:
    """Single searchable text unit with deterministic tenant and citation metadata."""

    chunk_id: str
    text: str
    company_id: str
    scope_type: str  # "watch" | "submission" | "feedback"
    play_id: str | None
    user_id: str | None
    rep_id: str | None
    asset_id: str | None
    asset_type: str
    file_name: str
    locator: str
    citation: str
    raw_file: str | None = None


def _point_id(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


def _pdf_display_name(json_file_name: str) -> str:
    return json_file_name.replace(".json", ".pdf")


def _table_short_label(table: dict, index: int) -> str:
    title = str(table.get("title") or "").strip()
    if ":" in title:
        return title.split(":", 1)[0].strip()
    return f"Table {index + 1}"


def _format_table_text(pdf_name: str, page: int, table: dict) -> str:
    title = table.get("title") or "Table"
    headers = table.get("headers") or []
    rows = table.get("rows") or []
    lines = [f"{pdf_name} (Page {page}) - {title}"]
    if headers:
        lines.append(" | ".join(str(h) for h in headers))
    for row in rows:
        lines.append(" | ".join(str(cell) for cell in row))
    return "\n".join(lines)


def _chunk_asset_json(
    asset_path: Path,
    asset_type: str,
    file_name: str,
    key_prefix: str,
    company_id: str,
    scope_type: str,
    play_id: str | None,
    user_id: str | None,
    rep_id: str | None,
    asset_id: str,
    context_header: str,
) -> list[ChunkRecord]:
    data = json.loads(asset_path.read_text(encoding="utf-8"))
    chunks: list[ChunkRecord] = []

    if asset_type == "pdf" and isinstance(data, list):
        pdf_name = _pdf_display_name(file_name)
        raw_pdf = f"/raw_assets/{pdf_name}"
        for page_obj in data:
            page = int(page_obj.get("page", 1))
            sections_text = "\n".join(
                f"{sec.get('heading', '')}: {sec.get('content', '')}"
                for sec in (page_obj.get("sections") or [])
            )
            page_body = "\n".join(
                part for part in [context_header, page_obj.get("text", ""), sections_text] if part
            )
            chunks.append(
                ChunkRecord(
                    chunk_id=_point_id(f"{key_prefix}:page:{page}"),
                    text=page_body,
                    company_id=company_id,
                    scope_type=scope_type,
                    play_id=play_id,
                    user_id=user_id,
                    rep_id=rep_id,
                    asset_id=asset_id,
                    asset_type="pdf",
                    file_name=pdf_name,
                    locator=f"Page {page}",
                    citation=f"[{pdf_name}: Page {page}]",
                    raw_file=raw_pdf,
                )
            )
            for idx, table in enumerate(page_obj.get("tables") or []):
                table_label = _table_short_label(table, idx)
                table_text = f"{context_header}\n{_format_table_text(pdf_name, page, table)}"
                chunks.append(
                    ChunkRecord(
                        chunk_id=_point_id(f"{key_prefix}:page:{page}:table:{idx}"),
                        text=table_text,
                        company_id=company_id,
                        scope_type=scope_type,
                        play_id=play_id,
                        user_id=user_id,
                        rep_id=rep_id,
                        asset_id=asset_id,
                        asset_type="pdf",
                        file_name=pdf_name,
                        locator=f"Page {page} - {table_label}",
                        citation=f"[{pdf_name}: Page {page} - {table_label}]",
                        raw_file=raw_pdf,
                    )
                )
        return chunks

    if asset_type in ("video", "audio") and isinstance(data, dict):
        media_label = "Video" if asset_type == "video" else "Audio"
        segments = data.get("segments") or []
        if segments:
            for idx, seg in enumerate(segments):
                start = seg.get("start", "00:00")
                end = seg.get("end", "00:00")
                speaker = seg.get("speaker")
                speaker_prefix = f"{speaker}: " if speaker else ""
                text = f"{context_header}\n[{start} - {end}] {speaker_prefix}{seg.get('text', '')}"
                chunks.append(
                    ChunkRecord(
                        chunk_id=_point_id(f"{key_prefix}:seg:{idx}"),
                        text=text,
                        company_id=company_id,
                        scope_type=scope_type,
                        play_id=play_id,
                        user_id=user_id,
                        rep_id=rep_id,
                        asset_id=asset_id,
                        asset_type=asset_type,
                        file_name=file_name,
                        locator=f"{start} - {end}",
                        citation=f"[{media_label}: {file_name} at {start} - {end}]",
                    )
                )
        else:
            full_text = data.get("full_transcript", "")
            chunks.append(
                ChunkRecord(
                    chunk_id=_point_id(f"{key_prefix}:full"),
                    text=f"{context_header}\n{full_text}",
                    company_id=company_id,
                    scope_type=scope_type,
                    play_id=play_id,
                    user_id=user_id,
                    rep_id=rep_id,
                    asset_id=asset_id,
                    asset_type=asset_type,
                    file_name=file_name,
                    locator="Full Transcript",
                    citation=f"[{media_label}: {file_name}]",
                )
            )
        return chunks

    if asset_type == "text" and isinstance(data, dict):
        full_text = data.get("full_text", "")
        chunks.append(
            ChunkRecord(
                chunk_id=_point_id(f"{key_prefix}:text"),
                text=f"{context_header}\n{full_text}",
                company_id=company_id,
                scope_type=scope_type,
                play_id=play_id,
                user_id=user_id,
                rep_id=rep_id,
                asset_id=asset_id,
                asset_type="text",
                file_name=file_name,
                locator="Text Response",
                citation=f"[Submission: {file_name}]",
            )
        )
        return chunks

    if asset_type == "image" and isinstance(data, dict):
        elements = "\n".join(
            f"{el.get('label', '')}: {el.get('description', '')}"
            for el in (data.get("visual_elements") or [])
        )
        tags = ", ".join(data.get("tags") or [])
        body = "\n".join(
            part
            for part in [
                context_header,
                data.get("alt_text", ""),
                f"OCR: {data.get('ocr_text', '')}" if data.get("ocr_text") else "",
                f"Tags: {tags}" if tags else "",
                elements,
            ]
            if part
        )
        png_name = file_name.replace(".json", ".png")
        chunks.append(
            ChunkRecord(
                chunk_id=_point_id(f"{key_prefix}:image"),
                text=body,
                company_id=company_id,
                scope_type=scope_type,
                play_id=play_id,
                user_id=user_id,
                rep_id=rep_id,
                asset_id=asset_id,
                asset_type="image",
                file_name=file_name,
                locator="Diagram",
                citation=f"[Image: {file_name}]",
                raw_file=f"/raw_assets/{png_name}",
            )
        )
        return chunks

    return chunks


def build_all_chunks() -> list[ChunkRecord]:
    """Read all Watch assets, Personal Submissions, and AI Coach Feedback into chunks."""
    assets_dir = Path(settings.data_dir) / "assets"
    all_chunks: list[ChunkRecord] = []

    with get_conn() as conn:
        with conn.cursor() as cur:
            # 1. Watch Rep knowledge assets
            cur.execute(
                """
                SELECT r.id AS rep_id, r.play_id, r.company_id, r.prompt_title, r.prompt_text,
                       p.title AS play_title, a.id AS asset_id, a.type AS asset_type, a.file_name
                FROM reps r
                JOIN plays p ON p.id = r.play_id
                JOIN assets a ON a.id = r.asset_id
                WHERE r.prompt_type = 'watch' AND r.asset_id IS NOT NULL
                ORDER BY r.id
                """
            )
            for row in cur.fetchall():
                asset_path = assets_dir / row["file_name"]
                if not asset_path.exists():
                    continue
                header = f"Play: {row['play_title']} | Rep: {row['prompt_title']} ({row['prompt_text']})"
                all_chunks.extend(
                    _chunk_asset_json(
                        asset_path=asset_path,
                        asset_type=row["asset_type"],
                        file_name=row["file_name"],
                        key_prefix=f"watch:{row['rep_id']}:{row['asset_id']}",
                        company_id=row["company_id"],
                        scope_type="watch",
                        play_id=row["play_id"],
                        user_id=None,
                        rep_id=row["rep_id"],
                        asset_id=row["asset_id"],
                        context_header=header,
                    )
                )

            # 2. Personal Practice Submissions
            cur.execute(
                """
                SELECT s.id AS submission_id, s.user_id, s.rep_id, s.company_id, s.submission_type,
                       a.id AS asset_id, a.type AS asset_type, a.file_name,
                       r.play_id, r.prompt_title, r.prompt_text
                FROM submissions s
                JOIN assets a ON a.id = s.asset_id
                LEFT JOIN reps r ON r.id = s.rep_id
                ORDER BY s.id
                """
            )
            for row in cur.fetchall():
                asset_path = assets_dir / row["file_name"]
                if not asset_path.exists():
                    continue
                rep_title = row["prompt_title"] or row["rep_id"]
                header = f"My Practice Submission ({row['submission_type']}) for {rep_title}"
                all_chunks.extend(
                    _chunk_asset_json(
                        asset_path=asset_path,
                        asset_type=row["asset_type"],
                        file_name=row["file_name"],
                        key_prefix=f"sub:{row['submission_id']}",
                        company_id=row["company_id"],
                        scope_type="submission",
                        play_id=row["play_id"],
                        user_id=row["user_id"],
                        rep_id=row["rep_id"],
                        asset_id=row["asset_id"],
                        context_header=header,
                    )
                )

            # 3. AI Coach Feedback on Practice Submissions
            cur.execute(
                """
                SELECT f.id AS feedback_id, f.submission_id, f.company_id, f.score, f.text,
                       s.user_id, s.rep_id, s.asset_id, r.play_id, r.prompt_title
                FROM feedback f
                JOIN submissions s ON s.id = f.submission_id
                LEFT JOIN reps r ON r.id = s.rep_id
                ORDER BY f.id
                """
            )
            for row in cur.fetchall():
                rep_title = row["prompt_title"] or row["rep_id"]
                body = (
                    f"AI Coach Feedback for {rep_title} (Submission {row['submission_id']}): "
                    f"Score {row['score']}/10. {row['text']}"
                )
                all_chunks.append(
                    ChunkRecord(
                        chunk_id=_point_id(f"fb:{row['feedback_id']}"),
                        text=body,
                        company_id=row["company_id"],
                        scope_type="feedback",
                        play_id=row["play_id"],
                        user_id=row["user_id"],
                        rep_id=row["rep_id"],
                        asset_id=row["asset_id"],
                        asset_type="feedback",
                        file_name=f"{row['submission_id']}_feedback",
                        locator=f"Score {row['score']}/10",
                        citation=f"[Coach Feedback: {rep_title} (Score {row['score']}/10)]",
                    )
                )

    return all_chunks
