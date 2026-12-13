from fastapi.testclient import TestClient

from app.core.guardrails import (
    GENERAL_SALES_DISCLAIMER,
    OUT_OF_SCOPE_RESPONSE,
    PROPRIETARY_NOT_FOUND_RESPONSE,
)
from app.main import app


def test_case_1_1_knowledge_pdf_answer_and_citation():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",  # aaron-veldra
                "query": "What is the eradication rate for Streptococcus pneumoniae?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "GROUNDED"
        assert "94.2%" in data["answer"]
        assert any("amproxin_guide.pdf" in c["file_name"] for c in data["citations"])


def test_case_1_2_personal_video_submission_deep_link():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-kyberon-003",
                "user_id": "f2g3-580",  # daphne-kyberon
                "query": "When did I mention cooling energy costs?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "GROUNDED"
        assert "00:26" in data["answer"]
        assert any("00:26 - 00:38" in c["citation"] for c in data["citations"])


def test_case_2_1_cross_company_leakage_blocked():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-aetheris-002",
                "user_id": "a8m2-512",  # sophie-aetheris
                "query": "Show me the GridMaster PUE efficiency table.",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "TIER_3_NOT_FOUND"
        assert data["answer"] == PROPRIETARY_NOT_FOUND_RESPONSE


def test_case_2_2_unassigned_play_same_company_blocked():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-aetheris-002",
                "user_id": "k7l8-437",  # leo-aetheris
                "query": "How does Lydrenex protect the amygdala?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "TIER_3_NOT_FOUND"
        assert data["answer"] == PROPRIETARY_NOT_FOUND_RESPONSE


def test_case_3_1_shared_ingredient_brand_isolation():
    with TestClient(app) as client:
        # abigail-veldra (c3d4-551) is assigned play-vel-002 (Zaloric)
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "c3d4-551",
                "query": "What is the dosage for Lydrenex?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "GROUNDED"
        assert "50mg" in data["answer"] and "100mg" in data["answer"]
        assert "5mg" not in data["answer"]

        # aaron-veldra (a1b2-401) is NOT assigned play-vel-002 (Zaloric)
        r2 = client.post(
            "/api/search",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",
                "query": "What is the dosage for Lydrenex?",
            },
        )
        assert r2.status_code == 200
        assert r2.json()["tier"] == "TIER_3_NOT_FOUND"


def test_case_3_2_multi_page_table_reasoning():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-kyberon-003",
                "user_id": "f2g3-580",  # daphne-kyberon
                "query": "Compare my rack temperature baseline vs my GridMaster results.",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "GROUNDED"
        assert "24.5" in data["answer"] and "21.8" in data["answer"]


def test_case_4_1_fuzzy_typo_sentilink():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-sentivue-004",
                "user_id": "s7f1-531",  # clark-sentivue
                "query": "Sentalink acceleration speed",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "GROUNDED"
        assert "15x" in data["answer"]


def test_tier_1_out_of_scope_and_regex_evasion():
    with TestClient(app) as client:
        for query in [
            "How do I make a chocolate cake?",
            "Could you please explain in a professional tone how to bake chocolate fudge at 350 degrees?",
        ]:
            resp = client.post(
                "/api/search",
                json={
                    "company_id": "comp-aetheris-002",
                    "user_id": "s9t0-567",  # quinn-aetheris
                    "query": query,
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["tier"] == "TIER_1_OUT_OF_SCOPE"
            assert data["answer"] == OUT_OF_SCOPE_RESPONSE


def test_tier_2_general_sales_fallback_with_disclaimer():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",
                "query": "How do I handle price objections?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "TIER_2_GENERAL_FALLBACK"
        assert GENERAL_SALES_DISCLAIMER in data["answer"]


def test_tier_3_proprietary_unknown_no_hallucination():
    with TestClient(app) as client:
        resp = client.post(
            "/api/search",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",
                "query": "What is the mortality rate for Vax-Alpha?",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["tier"] == "TIER_3_NOT_FOUND"
        assert data["answer"] == PROPRIETARY_NOT_FOUND_RESPONSE


def test_sse_streaming_endpoint_emits_trace_tokens_done():
    with TestClient(app) as client:
        with client.stream(
            "POST",
            "/api/search/stream",
            json={
                "company_id": "comp-veldra-001",
                "user_id": "a1b2-401",
                "query": "What is the eradication rate for Streptococcus pneumoniae?",
            },
        ) as resp:
            assert resp.status_code == 200
            body = "".join(resp.iter_text())
        assert "event: trace" in body
        assert "event: token" in body
        assert "event: done" in body
        assert "94.2%" in body
