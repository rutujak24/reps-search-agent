---
title: Reps Search Agent
emoji: 🔍
colorFrom: slate
colorTo: blue
sdk: gradio
sdk_version: 5.9.1
app_file: app.py
app_port: 7860
---

# Reps Search Agent

Multi-tenant search engine for Reps that lets sales representatives search their assigned training materials (Watch Reps) and personal practice history (Submissions + AI Coach Feedback).

## Quick Start

1. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Set `GEMINI_API_KEY` (or switch `LLM_PROVIDER=openai` and set `OPENAI_API_KEY`) in `.env`.
   *(Note: `seed_data.zip` auto-extracts `database/` and `assets/` into `./data/` on startup. Optionally unzip `raw_assets-*.zip` into `./data/` if you want clickable local PDF downloads.)*

2. Start all services (`postgres`, `qdrant`, `api`, `frontend`):
   ```bash
   docker-compose up --build -d
   ```

3. Open the app:
   - UI: http://localhost:3000
   - API docs: http://localhost:8000/docs
   - Health check: http://localhost:8000/health

4. Run tests:
   ```bash
   docker-compose exec -T api pytest -v
   ```

## How It Works

1. **Context & Scoping (`Postgres`):** Selecting a Company and User resolves only that user's active assigned `play_id`s and personal `submission_id`s.
2. **Intent Routing:** An LLM classifier routes each query into `OUT_OF_SCOPE`, `GENERAL_SALES`, `KNOWLEDGE_SEARCH`, `HISTORY_SEARCH`, or `HYBRID_SEARCH`.
3. **Pre-Filtered Vector Search (`Qdrant` + `fastembed`):** Modality chunks (PDF pages/tables, video/audio timestamp segments, images, text, and coach feedback) are filtered by `company_id`, `play_id`, and `user_id` before similarity search runs, plus a lightweight fuzzy token boost for minor typos.
4. **3-Tier Guardrails & Streaming:**
   - Out-of-scope queries return the boundary refusal immediately.
   - General sales questions without a match in assigned materials fall back to general sales knowledge with the required disclaimer.
   - Proprietary questions without grounding in retrieved chunks return the "not found" refusal instead of guessing.
   - Answers stream token-by-token over SSE alongside a collapsible Thought Trace and deep-linked citations.

## Architecture Decisions & Alternatives Considered

- **PostgreSQL vs. Oracle / MongoDB:** Chose PostgreSQL because the permission layer is relational (`users -> play_assignments -> reps -> submissions`), avoids Oracle licensing overhead, and matches the Reps stack.
- **Qdrant vs. Pinecone / Chroma:** Chose Qdrant for native payload filtering before vector search (`company_id`, `play_id`, `user_id`) and single-container Docker deployment without external cloud dependencies.
- **FastAPI vs. Flask:** Chose FastAPI for async SSE streaming and built-in Pydantic validation.
- **Router Pattern vs. Single Chain / Full Agent Loop:** Chose a lightweight router + single synthesis call to keep latency low and make the 3-tier guardrails predictable.
- **Plain HTML/JS + Nginx vs. React/Next.js:** Kept the UI minimal with zero build dependencies while proxying `/api/` with SSE buffering disabled.

## Production Changes Needed

- Replace the UI company/user dropdown with JWT/SSO authentication so identity comes from verified tokens.
- Move embedding and Qdrant ingestion out of API startup into an async background worker.
- Add per-tenant rate limiting, structured audit logs, and TLS/secrets management.
- Pair dense vectors with Qdrant sparse/BM25 vectors for larger corpora.

## Bonus Features Approach

- **Follow-up Recommendations & Rich Citations:** Recommend 2-3 incomplete Reps from the user's assigned Plays after each answer and open PDF/video citations directly at the target page or timestamp.
- **Feedback & Verified Truth Store:** Store thumbs-up/down and user corrections in a `verified_truths` table prioritized during retrieval, resolving conflicting SME edits via role weight or an approval queue.
- **Evaluation:** Track Retrieval Accuracy (`Recall@K` over labeled query-to-chunk pairs) and Answer Faithfulness (LLM check verifying claims against retrieved chunks).

## AI Usage

- Used an AI coding assistant to audit the source CSV/JSON files (catching the `comapny.json` filename typo and orphaned reference IDs before defining SQL foreign keys) and to structure the SSE prefix buffer so sentinel tokens do not leak during streaming.
