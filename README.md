# Reps "Knowledge-to-Action" Search Agent

A minimalistic, multi-tenant **Generative Search Engine** for **Reps**. Sales representatives select their Company and User profile and search across **only** their assigned training knowledge (**Watch Reps**) and personal **Practice submissions + AI Coach feedback**—with deterministic pre-vector permission filtering, 3-tier guardrails, token-by-token SSE streaming, and a collapsible Thought Trace.

---

## 1. Quick Start (One Command)

### Prerequisites
- Docker & `docker-compose`
- A Gemini API key (or OpenAI API key)

### Run
```bash
cp .env.example .env
# Add your GEMINI_API_KEY (or OPENAI_API_KEY) to .env
docker-compose up --build -d
```

- **Web UI:** http://localhost:3000
- **API Docs (Swagger):** http://localhost:8000/docs
- **Health & Index Counts:** http://localhost:8000/health

### Run Automated Test Suite
```bash
docker-compose exec -T api pytest -v
```
Tests cover all 20 checks across:
- Relational seeding & deterministic RBAC scope (`test_milestone_1.py`)
- Modality chunking, Qdrant pre-vector filtering & fuzzy typo matching (`test_vector_search.py`)
- Live LLM routing, 3-tier guardrails, brand isolation, multi-table reasoning & SSE streaming (`test_search_guardrails.py`)

---

## 2. Architecture & Request Flow

```text
Browser (Nginx :3000)
   │  POST /api/search/stream
   ▼
FastAPI Backend (:8000)
   ├─ 1. Deterministic Scope (PostgreSQL)
   │     └─ Resolves user's company_id, assigned active play_ids, own submission_ids
   ├─ 2. LLM Intent Router (no regex evasion)
   │     └─ OUT_OF_SCOPE | GENERAL_SALES | KNOWLEDGE_SEARCH | HISTORY_SEARCH | HYBRID_SEARCH
   ├─ 3. Pre-Filtered Hybrid Search (Qdrant + fastembed + fuzzy lexical boost)
   │     └─ Enforces company_id + play_id/user_id payload filter BEFORE vector similarity
   └─ 4. Guarded Token-by-Token SSE Stream (Gemini 2.5 Flash / OpenAI)
         └─ Emits: event: trace → event: token → event: done (with clickable citations)
```

### Real-Data Findings Handled
- `database/BigSpring_takehome_data - comapny.json` filename typo and `rep.csv` column names (`prompt_title`, `prompt_type`).
- Orphaned CSV references (`user_id = j0i9-305`, `play-hex-006..010`, `rep-hex-024`) are preserved safely without brittle foreign-key crashes while permission joins strictly enforce valid active records.
- PDF tables are serialized into dedicated row-preserving chunks so numeric/table queries (e.g., `94.2%`, `24.5°C` vs `21.8°C`, `50mg-100mg`) cite exact `[file.pdf: Page X - Table Y]`.

---

## 3. Component Choices & Alternatives Rejected

| Layer | Choice | Alternatives Considered & Rejected | Rationale |
| :--- | :--- | :--- | :--- |
| **API Framework** | **FastAPI (Python 3.10)** | **Flask** (sync-first, manual SSE/validation), **Node/Express** (weaker ML/embedding ecosystem) | Native async SSE streaming, Pydantic schema validation, auto OpenAPI docs, aligns with Reps AI stack. |
| **Relational DB** | **PostgreSQL 16** | **Oracle** (heavy licensing/footprint), **SQLite** (no concurrent server/network isolation), **MongoDB** (weak relational RBAC joins) | Fast relational joins for `users → play_assignments → reps → submissions`, aligns with Reps stack. |
| **Vector DB** | **Qdrant** | **Pinecone** (cloud-only, breaks local one-command Docker), **Chroma** (weaker production payload filtering/HNSW tuning), **pgvector** (wanted dedicated vector + payload index separation) | Native pre-vector `Filter` (`must`/`should`) on keyword-indexed `company_id`, `play_id`, `user_id` prevents cross-tenant leakage at the index layer. |
| **Embeddings** | **Local `fastembed` (`BAAI/bge-small-en-v1.5`)** | **Cloud-only embeddings** (adds latency/cost on every startup index & test run) | Runs locally inside Docker on CPU with `batch_size=16`, zero extra embedding API cost, deterministic 384-dim vectors. |
| **LLM Orchestration** | **Router Pattern** (`classify_intent` → scoped retrieval → guarded synthesizer) | **Single Chain** (harder to enforce strict 3-tier refusals), **Multi-Agent Planner** (excessive latency/token cost for search) | Low latency (1 fast JSON router call + 1 streamed synthesis), clean separation between Tier 1/2/3 guardrails, trivial to modify live. |
| **LLM Provider** | **Gemini 2.5 Flash** (with **OpenAI** fallback via `LLM_PROVIDER`) | **Local 7B Ollama** (requires GPU / 5GB+ download in Docker) | Fast SSE streaming, strong JSON routing, low cost, swappable via `.env`. |
| **Frontend** | **Minimal Vanilla JS + CSS behind Nginx** | **Next.js / React build pipeline** (heavy `node_modules`, slower builds & live-mod iteration) | Zero build step, `<250` lines of code, direct `ReadableStream` SSE parsing, proxy buffering disabled for real-time streaming. |

---

## 4. Production Hardening Checklist (Before Prod)
1. **Authentication & Session Identity:** Replace the UI Company/User dropdown with SSO/JWT auth middleware extracting verified `(company_id, user_id)` from signed tokens—never trust client-supplied IDs.
2. **Async Ingestion Worker:** Move PDF/video chunking and Qdrant upserts out of FastAPI `lifespan` into an event-driven queue (Celery/Temporal/Kafka) triggered on Play/Submission updates.
3. **Resilience & Rate Limiting:** Add Redis-backed per-tenant rate limits, circuit breakers, and structured OpenTelemetry tracing/audit logs for every guardrail trigger.
4. **Network & Secrets Security:** Restrict CORS, terminate TLS, store API keys in a secrets manager, and run Postgres/Qdrant on private subnets with automated snapshots.
5. **Hybrid Lexical Index:** Upgrade the in-memory fuzzy boost (`SequenceMatcher`) to Qdrant sparse/BM25 vectors + dense RRF fusion for larger corpora (100k+ chunks).

---

## 5. Bonus & Advanced Challenges (Design Notes)
* **Recommendations & Rich Citations:** Query adjacent incomplete Reps in the user's `assigned_plays` after answering; hydrate citation chips into a split-pane PDF/video previewer jumping to `#page=N` or video `t=seconds`.
* **Continual Learning & Verified Truth Store:** Add thumbs-up/down + "Submit Correction" stored in a `verified_truths` PostgreSQL/Qdrant table keyed by `(company_id, play_id)`. Prioritized retrieval checks `verified_truths` first; conflicting corrections between experts are resolved via SME role weight + consensus voting + approval queue.
* **Prompt Refinement:** Log downvoted/corrected traces, cluster failure modes (`OUT_OF_SCOPE` false positives vs. missed tables), and run offline DSPy/few-shot prompt optimization gated by regression tests.
* **Evaluation Framework:** Measure **Retrieval Accuracy** (`Recall@K` / `MRR` over golden `(user_id, query, expected_asset_locator)` pairs) and **Answer Faithfulness** (LLM-as-a-judge checking every claim against retrieved chunk text + zero guardrail leaks).

---

## 6. AI Usage Notes
1. **Dirty-Data Discovery & Schema Resilience:** Used AI-assisted inspection scripts to audit all 8 CSV/JSON tables and 63 asset files, catching `comapny.json`, `prompt_title`/`prompt_type`, and orphaned IDs (`j0i9-305`, `play-hex-006..010`, `rep-hex-024`) before writing SQL schemas.
2. **Prefix Buffering for Guarded Streaming:** Prompted AI to design a safe SSE stream buffer in `search_engine.py` that holds only the initial sentinel prefix (`__NOT_FOUND__`) so Tier 3 refusals never leak partial tokens while grounded answers still stream token-by-token.

---

## 7. Live-Mod Cheat Sheet (Tech-Lead Call)
Need to tweak behavior live during review? Only edit one small file:
- **Guardrail text or prompts:** `backend/app/core/guardrails.py`
- **Top-K or relevance score threshold:** `.env` or `backend/app/core/config.py` (`TOP_K`, `MIN_RELEVANCE_SCORE`)
- **Fuzzy typo weight or Qdrant pre-filter:** `backend/app/services/vector_store.py` (`_build_scope_filter`, `0.25 * lex`)
- **Router / Tier logic:** `backend/app/services/search_engine.py` (`stream_search_events`)
- **UI quick prompts / styling:** `frontend/index.html`, `frontend/app.js`
