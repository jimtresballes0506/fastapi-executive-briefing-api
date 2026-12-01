import json
import os
import time

import httpx

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class AIServiceError(Exception):
    """Raised when the upstream Gemini API fails after retries or returns invalid output."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def build_briefing_prompt(
    client_name: str,
    company_name: str,
    company_url: str,
    meeting_goal: str,
    website_data: dict,
) -> str:
    if website_data.get("fetch_status") == "ok":
        website_context = (
            f"Website Title: {website_data.get('page_title', '')}\n"
            f"Meta Description: {website_data.get('meta_description', '')}\n"
            f"Public Website Excerpt:\n{website_data.get('text_excerpt', '')}"
        )
    else:
        website_context = (
            f"Live website could not be fetched ({website_data.get('reason', 'unknown error')}). "
            "Do NOT invent specific company facts; list missing details under data_gaps."
        )

    return (
        "You are an executive concierge research specialist preparing a 1-page pre-meeting brief.\n"
        "Return ONLY valid JSON with these exact keys:\n"
        '- "company_overview": concise 2-3 sentence overview grounded ONLY in the provided context\n'
        '- "key_offerings": array of 2-4 short strings summarizing core products/services\n'
        '- "talking_points": array of 3-5 tailored talking points aligned with the meeting goal\n'
        '- "smart_questions": array of 3 thoughtful discovery questions the executive should ask\n'
        '- "data_gaps": array of 1-3 items the executive assistant should verify manually before the call\n\n'
        f"Client Name: {client_name}\n"
        f"Company Name: {company_name}\n"
        f"Company URL: {company_url}\n"
        f"Meeting Goal: {meeting_goal}\n\n"
        f"--- PUBLIC CONTEXT ---\n{website_context}"
    )


def generate_executive_brief(
    client_name: str,
    company_name: str,
    company_url: str,
    meeting_goal: str,
    website_data: dict,
    api_key: str,
    max_retries: int = 3,
) -> dict:
    if not api_key or api_key == "paste-your-gemini-api-key-here":
        raise AIServiceError(
            "Server misconfigured: GEMINI_API_KEY is missing in .env.",
            status_code=500,
        )

    url = GEMINI_ENDPOINT_TEMPLATE.format(model=GEMINI_MODEL)
    prompt = build_briefing_prompt(
        client_name=client_name,
        company_name=company_name,
        company_url=company_url,
        meeting_goal=meeting_goal,
        website_data=website_data,
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }

    last_error = "Unknown upstream error"
    for attempt in range(1, max_retries + 1):
        try:
            with httpx.Client(timeout=20.0) as client:
                response = client.post(url, headers=headers, json=body)

            # Retry transient rate-limit (429) or server demand spikes (5xx)
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = f"Gemini returned HTTP {response.status_code}"
                if attempt < max_retries:
                    time.sleep(2 ** (attempt - 1))  # 1s, then 2s backoff
                    continue
                raise AIServiceError(
                    f"AI service temporarily unavailable after {max_retries} attempts ({last_error}).",
                    status_code=503,
                )

            if response.status_code >= 400:
                raise AIServiceError(
                    f"Gemini API rejected the request (HTTP {response.status_code}).",
                    status_code=502,
                )

            data = response.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            if not raw_text:
                raise AIServiceError("Gemini returned an empty response.", status_code=502)

            parsed = json.loads(raw_text)
            return {
                "company_overview": str(parsed.get("company_overview", "")).strip(),
                "key_offerings": [str(x).strip() for x in parsed.get("key_offerings", []) if str(x).strip()],
                "talking_points": [str(x).strip() for x in parsed.get("talking_points", []) if str(x).strip()],
                "smart_questions": [str(x).strip() for x in parsed.get("smart_questions", []) if str(x).strip()],
                "data_gaps": [str(x).strip() for x in parsed.get("data_gaps", []) if str(x).strip()],
            }
        except httpx.TimeoutException:
            last_error = "Gemini API timed out"
            if attempt < max_retries:
                time.sleep(2 ** (attempt - 1))
                continue
            raise AIServiceError("Gemini API timed out after retries.", status_code=504)
        except json.JSONDecodeError as exc:
            raise AIServiceError("Gemini returned invalid JSON.", status_code=502) from exc
        except httpx.HTTPError as exc:
            raise AIServiceError(
                f"Network error calling Gemini: {type(exc).__name__}", status_code=502
            ) from exc

    raise AIServiceError(last_error, status_code=502)