from fastapi.testclient import TestClient

import main
from ai_client import AIServiceError, build_briefing_prompt
from scraper import clean_html_to_text

client = TestClient(main.app)

TEST_SERVICE_KEY = "unit-test-secret-key"


def _set_test_keys(monkeypatch):
    monkeypatch.setattr(main, "SERVICE_API_KEY", TEST_SERVICE_KEY)
    monkeypatch.setattr(main, "GEMINI_API_KEY", "fake-gemini-key")


def test_health_check_returns_200():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "executive-briefing-api",
    }


def test_briefing_rejects_missing_api_key(monkeypatch):
    _set_test_keys(monkeypatch)
    response = client.post(
        "/briefing",
        json={
            "client_name": "Sarah Chen",
            "company_name": "Stripe",
            "company_url": "https://stripe.com",
            "meeting_goal": "Explore executive travel automation partnership",
        },
    )
    assert response.status_code == 401


def test_briefing_rejects_wrong_api_key(monkeypatch):
    _set_test_keys(monkeypatch)
    response = client.post(
        "/briefing",
        headers={"x-api-key": "wrong-key"},
        json={
            "client_name": "Sarah Chen",
            "company_name": "Stripe",
            "company_url": "https://stripe.com",
            "meeting_goal": "Explore executive travel automation partnership",
        },
    )
    assert response.status_code == 401


def test_briefing_rejects_invalid_url_with_422(monkeypatch):
    _set_test_keys(monkeypatch)
    response = client.post(
        "/briefing",
        headers={"x-api-key": TEST_SERVICE_KEY},
        json={
            "client_name": "Sarah Chen",
            "company_name": "Stripe",
            "company_url": "not-a-valid-url",
            "meeting_goal": "Explore executive travel automation partnership",
        },
    )
    assert response.status_code == 422


def test_briefing_blocks_ssrf_localhost_and_loopback(monkeypatch):
    _set_test_keys(monkeypatch)
    for blocked_url in ("http://localhost:5678", "http://127.0.0.1:8000/health"):
        response = client.post(
            "/briefing",
            headers={"x-api-key": TEST_SERVICE_KEY},
            json={
                "client_name": "Attacker",
                "company_name": "Internal",
                "company_url": blocked_url,
                "meeting_goal": "Attempt internal network access",
            },
        )
        assert response.status_code == 400
        assert "Blocked URL" in response.json()["detail"]


def test_clean_html_strips_scripts_styles_and_caps_length():
    raw_html = """
    <html>
      <head>
        <title>Acme Corp | Cloud Ops</title>
        <meta name="description" content="Enterprise cloud automation platform." />
        <style>.hidden { display: none; }</style>
        <script>console.log("secret tracker");</script>
      </head>
      <body>
        <nav>Home Pricing Login</nav>
        <main><h1>Automate Operations</h1><p>We streamline executive workflows.</p></main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    cleaned = clean_html_to_text(raw_html, max_chars=45)
    assert cleaned["page_title"] == "Acme Corp | Cloud Ops"
    assert cleaned["meta_description"] == "Enterprise cloud automation platform."
    assert "secret tracker" not in cleaned["text_excerpt"]
    assert "display: none" not in cleaned["text_excerpt"]
    assert "Automate Operations" in cleaned["text_excerpt"]
    assert cleaned["char_count"] <= 45
    assert cleaned["truncated"] is True


def test_briefing_success_returns_structured_response(monkeypatch):
    _set_test_keys(monkeypatch)

    monkeypatch.setattr(
        main,
        "fetch_company_website",
        lambda url: {
            "fetch_status": "ok",
            "http_status": 200,
            "page_title": "Stripe | Financial Infrastructure",
            "meta_description": "Financial infrastructure to grow your revenue.",
            "text_excerpt": "Stripe builds programmable financial services for businesses.",
            "char_count": 60,
        },
    )

    monkeypatch.setattr(
        main,
        "generate_executive_brief",
        lambda **kwargs: {
            "company_overview": "Stripe provides programmable financial infrastructure.",
            "key_offerings": ["Payments API", "Billing automation"],
            "talking_points": ["Discuss automated executive travel reconciliation"],
            "smart_questions": ["Which finance workflows currently require manual ops?"],
            "data_gaps": ["Verify Sarah Chen's current title before the call."],
        },
    )

    response = client.post(
        "/briefing",
        headers={"x-api-key": TEST_SERVICE_KEY},
        json={
            "client_name": "Sarah Chen",
            "company_name": "Stripe",
            "company_url": "https://stripe.com",
            "meeting_goal": "Explore executive travel automation partnership",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["website_fetch_status"] == "ok"
    assert body["brief"]["company_overview"].startswith("Stripe")
    assert len(body["brief"]["talking_points"]) == 1


def test_briefing_propagates_upstream_503_gracefully(monkeypatch):
    _set_test_keys(monkeypatch)
    monkeypatch.setattr(
        main,
        "fetch_company_website",
        lambda url: {"fetch_status": "unavailable", "reason": "HTTP 403"},
    )

    def _raise_503(**kwargs):
        raise AIServiceError("AI service temporarily unavailable", status_code=503)

    monkeypatch.setattr(main, "generate_executive_brief", _raise_503)

    response = client.post(
        "/briefing",
        headers={"x-api-key": TEST_SERVICE_KEY},
        json={
            "client_name": "Sarah Chen",
            "company_name": "Stripe",
            "company_url": "https://stripe.com",
            "meeting_goal": "Explore executive travel automation partnership",
        },
    )
    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"]


def test_prompt_enforces_no_hallucination_when_website_unavailable():
    prompt = build_briefing_prompt(
        client_name="Sarah Chen",
        company_name="PrivateCo",
        company_url="https://privateco.example",
        meeting_goal="Intro call",
        website_data={"fetch_status": "unavailable", "reason": "HTTP 403"},
    )
    assert "Do NOT invent specific company facts" in prompt
    assert "data_gaps" in prompt
