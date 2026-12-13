from fastapi.testclient import TestClient

from app.main import app


def test_health_and_seeded_counts():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["tables"] == {
            "companies": 5,
            "users": 224,
            "plays": 15,
            "play_assignments": 94,
            "reps": 37,
            "assets": 63,
            "submissions": 42,
            "feedback": 42,
        }


def test_company_and_user_listing():
    with TestClient(app) as client:
        companies = client.get("/api/companies").json()["companies"]
        assert len(companies) == 5

        veldra_users = client.get("/api/companies/comp-veldra-001/users").json()["users"]
        usernames = {u["username"] for u in veldra_users}
        assert "aaron-veldra" in usernames
        assert "daphne-kyberon" not in usernames


def test_cross_company_scope_rejected():
    with TestClient(app) as client:
        # aaron-veldra (a1b2-401) belongs to comp-veldra-001, not comp-aetheris-002
        resp = client.get("/api/companies/comp-aetheris-002/users/a1b2-401/scope")
        assert resp.status_code == 404


def test_assigned_vs_unassigned_play_scope():
    with TestClient(app) as client:
        # leo-aetheris (k7l8-437) is assigned play-aet-001 (Somnirel), not play-aet-002 (Nuvia)
        scope = client.get("/api/companies/comp-aetheris-002/users/k7l8-437/scope").json()
        assert scope["allowed_play_ids"] == ["play-aet-001"]
        assert scope["allowed_submission_ids"] == []


def test_personal_submission_isolation():
    with TestClient(app) as client:
        # daphne-kyberon (f2g3-580) only sees her own submission sub-kyb-001
        scope = client.get("/api/companies/comp-kyberon-003/users/f2g3-580/scope").json()
        assert scope["allowed_play_ids"] == ["play-kyb-001"]
        assert scope["allowed_submission_ids"] == ["sub-kyb-001"]
        assert scope["allowed_submission_asset_ids"] == ["ast-sub-kyb-001"]
