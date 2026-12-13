from fastapi.testclient import TestClient

from app.main import app


def test_knowledge_pdf_retrieval_and_citation():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search/retrieve",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",  # aaron-veldra
                "query": "What is the eradication rate for Streptococcus pneumoniae?",
            },
        )
        assert resp.status_code == 200
        hits = resp.json()["hits"]
        assert len(hits) > 0
        top_text = " ".join(h["text"] for h in hits)
        assert "94.2%" in top_text
        assert any("amproxin_guide.pdf: Page 1" in h["citation"] for h in hits)


def test_personal_video_submission_deep_link():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search/retrieve",
            json={
                "company_id": "comp-kyberon-003",
                "user_id": "f2g3-580",  # daphne-kyberon
                "query": "When did I mention cooling energy costs?",
                "source_mode": "history",
            },
        )
        assert resp.status_code == 200
        hits = resp.json()["hits"]
        assert len(hits) > 0
        assert any("32 percent" in h["text"] and "00:26 - 00:38" in h["citation"] for h in hits)


def test_cross_company_and_unassigned_play_blocked_before_vector_search():
    with TestClient(app) as client:
        # Case 2.1: sophie-aetheris searching Kyberon GridMaster
        r1 = client.post(
            "/api/search/retrieve",
            json={
                "company_id": "comp-aetheris-002",
                "user_id": "a8m2-512",
                "query": "Show me the GridMaster PUE efficiency table",
            },
        )
        assert r1.status_code == 200
        for h in r1.json()["hits"]:
            assert h["company_id"] == "comp-aetheris-002"
            assert "GridMaster" not in h["text"]

        # Case 2.2: leo-aetheris searching unassigned Nuvia play
        r2 = client.post(
            "/api/search/retrieve",
            json={
                "company_id": "comp-aetheris-002",
                "user_id": "k7l8-437",
                "query": "How does Lydrenex protect the amygdala?",
            },
        )
        assert r2.status_code == 200
        for h in r2.json()["hits"]:
            assert h["play_id"] != "play-aet-002"
            assert "Lydrenex" not in h["text"]


def test_fuzzy_typo_matching_on_sentilink():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search/retrieve",
            json={
                "company_id": "comp-sentivue-004",
                "user_id": "s7f1-531",  # clark-sentivue
                "query": "Sentalink acceleration speed",
            },
        )
        assert resp.status_code == 200
        hits = resp.json()["hits"]
        assert len(hits) > 0
        assert any("15x" in h["text"] and "04:11" in h["citation"] for h in hits)
