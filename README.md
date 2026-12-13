# Reps Knowledge-to-Action Search Agent

A minimalistic, multi-tenant Generative Search Engine for **Reps** that retrieves grounded answers from a sales representative's **assigned Plays (Watch Reps)** and **personal Practice history (Submissions + AI Coach Feedback)**, with deterministic pre-vector tenant partitioning and strict 3-tier guardrails.

## Incremental Build Milestones
- **Milestone 1 (Current):** Data extraction, PostgreSQL relational schema, idempotent seed loader, and deterministic Company/User RBAC scope API.
- **Milestone 2:** Modality-aware chunking + Qdrant vector indexing with pre-vector tenant filters.
- **Milestone 3:** LLM intent router, hybrid scoped retrieval, 3-tier guardrails, and token-by-token SSE streaming.
- **Milestone 4:** Minimalist streaming UI with Company/User context switcher, loading skeletons, collapsible Thought Trace, and deep-link citations.
- **Milestone 5:** Full end-to-end test suite, architecture rationale, and live-mod documentation.

## Quick Start (Milestone 1)
```bash
cp .env.example .env
docker-compose up --build -d
curl http://localhost:8000/health
```
