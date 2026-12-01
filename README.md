# Executive Pre-Meeting Briefing API (Python + FastAPI)

A production-style **Python REST API** built with **FastAPI** that helps executive assistants prepare for VIP client calls: it accepts a client's details and public company website via `POST /briefing`, safely fetches and cleans public webpage content with **SSRF protection**, calls the **Gemini REST API** with exponential-backoff retries, and returns a strictly typed JSON executive briefing.

Designed both as a standalone REST microservice and as a custom backend that low-code automation platforms (**n8n**, **Make**, **Zapier**) can call via HTTP `POST`.

---

## Architecture

```mermaid
flowchart LR
    C["Caller\n(Swagger / n8n / Make / curl)"] -->|"POST /briefing\nHeader: x-api-key"| A["1. FastAPI Auth & Validation\nTiming-Safe Key Check (401)\nPydantic Schema Check (422)"]
    A --> B["2. scraper.py\nSSRF IP/Redirect Guardrail (400)\nhttpx GET + BeautifulSoup Clean\n4,000-Char Token Cap"]
    B --> C2["3. ai_client.py\nGemini REST API POST\nStructured JSON + Retries (1s/2s)\nAnti-Hallucination Grounding"]
    C2 --> D["4. Typed BriefingResponse\n200 OK Structured JSON\nOverview, Offerings, Talking Points,\nQuestions & Data Gaps"]
```

---

## Key Engineering & Security Highlights

- **Timing-Safe Header Authentication (`verify_api_key`):** Protects `POST /briefing` with an `x-api-key` HTTP header checked via `secrets.compare_digest()` (`401 Unauthorized` on missing/invalid keys), loaded strictly from `.env` (never hardcoded).
- **SSRF Protection (`validate_public_url` in [`scraper.py`](scraper.py)):** Resolves user-supplied hostnames via DNS and blocks `localhost`, private, loopback (`127.0.0.1`), link-local (`169.254.x.x`), multicast, and reserved IPs with `400 Bad Request`—including re-validating redirect destinations before following a redirect.
- **HTML Noise Stripping & Token Cost Control (`clean_html_to_text`):** Uses `BeautifulSoup` to remove `<script>`, `<style>`, `<nav>`, `<header>`, `<footer>`, and `<svg>` tags and caps extracted text at `4,000` characters.
- **Graceful Degradation & Anti-Hallucination Grounding:** If a website blocks bots (`403`) or times out (`10s`), the service degrades cleanly (`website_fetch_status: "unavailable"`) and explicitly instructs Gemini *not* to invent company facts, listing items to verify manually under `data_gaps`.
- **Direct Gemini REST API + Exponential Backoff Retries ([`ai_client.py`](ai_client.py)):** Calls `POST .../gemini-3.5-flash-lite:generateContent` with `responseMimeType: "application/json"`, automatically retrying transient `429`/`5xx`/timeout failures (`1s`, `2s` backoff) before surfacing a clean `503`/`504`.
- **Strict Pydantic Request & Response Contracts (`BriefingRequest` / `BriefingResponse`):** Enforces URL/length validation (`422`), guarantees response structure, and auto-generates interactive **Swagger UI (`/docs`)**.
- **Automated Offline Test Suite (`pytest`):** 9 unit and API integration tests in [`tests/test_api.py`](tests/test_api.py) using FastAPI's `TestClient` and `monkeypatch` (zero live API quota spent during testing).

---

## API Reference

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Liveness check (`{"status": "ok", "service": "executive-briefing-api"}`) |
| `POST` | `/briefing` | `x-api-key` header | Researches public company URL and returns a structured executive briefing |

### Example Request (`curl` or n8n/Make HTTP `POST`)

```bash
curl -X POST "http://127.0.0.1:8000/briefing" \
  -H "Content-Type: application/json" \
  -H "x-api-key: YOUR_SERVICE_API_KEY" \
  -d '{
    "client_name": "Sarah Chen",
    "company_name": "Stripe",
    "company_url": "https://stripe.com",
    "meeting_goal": "Explore partnership for executive travel automation"
  }'
```

### Example `200 OK` Response

```json
{
  "status": "ok",
  "client_name": "Sarah Chen",
  "company_name": "Stripe",
  "company_url": "https://stripe.com/",
  "meeting_goal": "Explore partnership for executive travel automation",
  "website_fetch_status": "ok",
  "brief": {
    "company_overview": "Stripe builds programmable financial infrastructure and payment automation tools for internet businesses.",
    "key_offerings": [
      "Global payments processing",
      "Billing and revenue automation"
    ],
    "talking_points": [
      "Connect executive travel reconciliation pain points to programmable payment workflows."
    ],
    "smart_questions": [
      "Which executive or partner expense workflows still rely on manual approvals today?"
    ],
    "data_gaps": [
      "Confirm Sarah Chen's current role and decision scope prior to the call."
    ]
  }
}
```

---

## Quick Start (Run Locally)

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
# Edit .env with your own SERVICE_API_KEY and GEMINI_API_KEY

# 4. Run the offline automated test suite
pytest -v

# 5. Start the API server
uvicorn main:app --reload
```

Open interactive Swagger docs at **`http://127.0.0.1:8000/docs`**.

---

## Repository Structure

| Path | Description |
| :--- | :--- |
| [`main.py`](main.py) | FastAPI application, Pydantic schemas, `x-api-key` auth dependency, and endpoints |
| [`scraper.py`](scraper.py) | SSRF IP/redirect validation, `httpx` fetcher, and `BeautifulSoup` HTML cleaner |
| [`ai_client.py`](ai_client.py) | Gemini REST API client with grounded prompting and exponential-backoff retries |
| [`tests/test_api.py`](tests/test_api.py) | 9 automated `pytest` tests (`401`, `422`, SSRF `400`, HTML cleaning, `200`, `503`) |
| [`docs/SOP-executive-briefing-api.md`](docs/SOP-executive-briefing-api.md) | 1-page nontechnical SOP written for executive assistants |
| [`.env.example`](.env.example) | Safe environment variable template (real `.env` is gitignored) |
| [`requirements.txt`](requirements.txt) | Python dependencies |
| [`assets/README.md`](assets/README.md) | Checklist for adding Swagger UI and response screenshots |
