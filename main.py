import os
import secrets
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from ai_client import AIServiceError, generate_executive_brief
from scraper import fetch_company_website

load_dotenv()
SERVICE_API_KEY = os.getenv("SERVICE_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

app = FastAPI(
    title="Executive Pre-Meeting Briefing API",
    description="Secure Python REST API that researches a public company website and generates a structured executive briefing via Gemini.",
    version="1.0.0",
)


class BriefingRequest(BaseModel):
    client_name: str = Field(..., min_length=2, max_length=100, examples=["Sarah Chen"])
    company_name: str = Field(..., min_length=2, max_length=120, examples=["Stripe"])
    company_url: HttpUrl = Field(..., examples=["https://stripe.com"])
    meeting_goal: str = Field(
        ...,
        min_length=5,
        max_length=500,
        examples=["Explore partnership for executive travel automation"],
    )


class BriefContent(BaseModel):
    company_overview: str
    key_offerings: list[str]
    talking_points: list[str]
    smart_questions: list[str]
    data_gaps: list[str]


class BriefingResponse(BaseModel):
    status: str
    client_name: str
    company_name: str
    company_url: str
    meeting_goal: str
    website_fetch_status: str
    brief: BriefContent


def verify_api_key(x_api_key: str | None = Header(default=None)):
    if not SERVICE_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="Server misconfigured: SERVICE_API_KEY is not set.",
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, SERVICE_API_KEY):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: missing or invalid x-api-key header.",
        )
    return True


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "executive-briefing-api"}


@app.post(
    "/briefing",
    response_model=BriefingResponse,
    dependencies=[Depends(verify_api_key)],
)
def generate_briefing(payload: BriefingRequest):
    try:
        website_data = fetch_company_website(str(payload.company_url))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        brief = generate_executive_brief(
            client_name=payload.client_name,
            company_name=payload.company_name,
            company_url=str(payload.company_url),
            meeting_goal=payload.meeting_goal,
            website_data=website_data,
            api_key=GEMINI_API_KEY,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    return BriefingResponse(
        status="ok",
        client_name=payload.client_name,
        company_name=payload.company_name,
        company_url=str(payload.company_url),
        meeting_goal=payload.meeting_goal,
        website_fetch_status=website_data.get("fetch_status", "unavailable"),
        brief=BriefContent(**brief),
    )