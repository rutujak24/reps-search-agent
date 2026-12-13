# Reps Knowledge-to-Action Search Agent

A minimalistic, multi-tenant Generative Search Engine for **Reps** that retrieves grounded answers from a sales representative's **assigned Plays (Watch Reps)** and **personal Practice history (Submissions + AI Coach Feedback)**, with deterministic pre-vector tenant partitioning and strict 3-tier guardrails.

## Incremental Build Milestones
- **Step 1 (`initial-commit` → `develop`):** Data extraction, PostgreSQL tables, idempotent seed loader, and Company/User permission scope API.
- **Step 2 (`vector-search` → `develop`, Current):** Modality-aware chunking (PDF pages & tables, Video/Audio timestamps, Images, Text, Feedback) + Qdrant vector DB with strict pre-vector tenant filters and fuzzy typo matching.
- **Step 3 (`llm-guardrails`):** Intent router, 3-tier guardrails, grounded answers with citations, and token-by-token streaming.
- **Step 4 (`web-ui`):** Minimal streaming UI with Company/User selector, skeletons, and collapsible Thought Trace.
- **Step 5 (`docs-and-tests`):** Full scenario test suite, architecture notes, and live-mod guide.

## Quick Start
```bash
cp .env.example .env
docker-compose up --build -d
```
Check health & indexed count:
```bash
curl http://localhost:8000/health
```
Run tests inside the API container:
```bash
docker-compose exec -T api pytest -v
```
