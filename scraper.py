import ipaddress
import re
import socket
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

MAX_TEXT_CHARS = 4000


def validate_public_url(url: str) -> None:
    """
    SSRF protection: block non-HTTP(S) schemes and any hostname that resolves
    to a private, loopback (localhost), link-local, or reserved IP address.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only public http:// or https:// URLs are allowed.")

    hostname = parsed.hostname.lower()
    if hostname in ("localhost", "localhost.localdomain"):
        raise ValueError("Blocked URL: localhost addresses are not allowed.")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname: {hostname}") from exc

    for entry in addr_info:
        ip_str = entry[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Blocked URL: {hostname} resolves to a non-public IP.")


def clean_html_to_text(html: str, max_chars: int = MAX_TEXT_CHARS) -> dict:
    """Strip scripts/styles/navigation noise and cap text length for LLM token control."""
    soup = BeautifulSoup(html, "html.parser")

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta_desc_tag = soup.find("meta", attrs={"name": "description"})
    meta_description = (
        meta_desc_tag.get("content", "").strip() if meta_desc_tag else ""
    )

    for tag in soup(["script", "style", "noscript", "svg", "iframe", "header", "footer", "nav"]):
        tag.decompose()

    raw_text = soup.get_text(separator=" ", strip=True)
    clean_text = re.sub(r"\s+", " ", raw_text).strip()
    truncated = len(clean_text) > max_chars
    clean_text = clean_text[:max_chars]

    return {
        "page_title": title,
        "meta_description": meta_description,
        "text_excerpt": clean_text,
        "char_count": len(clean_text),
        "truncated": truncated,
    }


def fetch_company_website(url: str) -> dict:
    """
    Safely fetch a public company homepage with SSRF checks and timeouts.
    Degrades gracefully if the target site blocks bots or times out.
    """
    validate_public_url(url)

    headers = {
        "User-Agent": "ExecutiveBriefingBot/1.0 (+portfolio-demo)",
        "Accept": "text/html,application/xhtml+xml",
    }

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            response = client.get(url, headers=headers)

            # Follow at most 1 redirect, re-checking SSRF on the redirect destination
            if response.is_redirect and response.headers.get("location"):
                redirect_url = str(response.url.join(response.headers["location"]))
                validate_public_url(redirect_url)
                response = client.get(redirect_url, headers=headers)

        if response.status_code >= 400:
            return {
                "fetch_status": "unavailable",
                "http_status": response.status_code,
                "reason": f"Website returned HTTP {response.status_code}.",
                "page_title": "",
                "meta_description": "",
                "text_excerpt": "",
                "char_count": 0,
            }

        cleaned = clean_html_to_text(response.text)
        return {
            "fetch_status": "ok",
            "http_status": response.status_code,
            "final_url": str(response.url),
            **cleaned,
        }
    except httpx.TimeoutException:
        return {
            "fetch_status": "unavailable",
            "http_status": None,
            "reason": "Request timed out after 10 seconds.",
            "page_title": "",
            "meta_description": "",
            "text_excerpt": "",
            "char_count": 0,
        }
    except httpx.HTTPError as exc:
        return {
            "fetch_status": "unavailable",
            "http_status": None,
            "reason": f"Network error: {type(exc).__name__}",
            "page_title": "",
            "meta_description": "",
            "text_excerpt": "",
            "char_count": 0,
        }