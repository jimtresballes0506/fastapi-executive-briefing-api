# SOP: Using the Executive Pre-Meeting Briefing API

**Audience:** Executive Assistants & Operations Staff (Nontechnical)  
**Owner:** AI Automation Specialist  
**Service:** Executive Pre-Meeting Briefing API (FastAPI + Gemini)

---

## 1. Purpose

Before an executive meets a new VIP client or partner, this service automatically reviews the company's public website and produces a structured 1-page briefing containing a **Company Overview**, **Key Offerings**, **Tailored Talking Points**, **Smart Questions**, and **Data Gaps to Verify Manually**.

---

## 2. How to Generate a Briefing

You can trigger a briefing either through our connected **n8n/Make intake form** or directly via the browser playground (`/docs`):

1. Provide 4 inputs:
   - **Client Name** (e.g., `Sarah Chen`)
   - **Company Name** (e.g., `Stripe`)
   - **Company Website URL** (public `https://...` homepage only)
   - **Meeting Goal** (1 sentence describing the objective of the call)
2. Wait **3–6 seconds** for the briefing JSON/summary to return.
3. **Always review `data_gaps` before sending the brief to the executive:**
   - Check the client's exact title/role on LinkedIn or CRM.
   - If `website_fetch_status` says **`unavailable`**, the company's website blocked automated reading—verify company details manually before the meeting.

---

## 3. Security & Data-Handling Rules

- **Never share the `x-api-key`** in emails, screenshots, or public chats.
- **Only submit public company URLs** (`https://...`). Internal links (`localhost`, intranet portals, private Google Docs, or password-protected dashboards) are intentionally blocked by security controls.
- **Do not include confidential client financials, passwords, or private personal info** inside the `meeting_goal` field.

---

## 4. Troubleshooting & Escalation

| Error / Status | What It Means | What To Do |
| :--- | :--- | :--- |
| **`401 Unauthorized`** | Missing or incorrect `x-api-key` | Confirm your automation connection uses the current team API key; contact the Automation Specialist if it was rotated. |
| **`400 Bad Request` (`Blocked URL`)** | A non-public/internal URL was entered | Replace it with the company's public `https://` homepage URL. |
| **`422 Unprocessable Entity`** | A required field is missing or the URL format is invalid | Make sure the URL starts with `https://` and all 4 fields are filled in. |
| **`503 Service Unavailable`** | The AI service had a temporary spike (even after 3 automatic retries) | Wait 1–2 minutes and retry once; if it persists, escalate to the Automation Specialist. |
