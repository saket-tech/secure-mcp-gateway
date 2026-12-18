"""Bidirectional GitHub webhook verification and outbound PR comment client."""

import hashlib
import hmac
from typing import Any

import httpx

from ..config import settings


def verify_github_signature(raw_body: bytes, signature_header: str, secret: str = "") -> bool:
    """Verify GitHub X-Hub-Signature-256 using constant-time comparison."""
    effective_secret = secret or settings.github_webhook_secret
    if not effective_secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(effective_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


async def post_github_pr_comment(repo: str, pr_number: int, body: str) -> dict[str, Any]:
    """Post an outbound comment to a real GitHub PR via GITHUB_TOKEN."""
    if not settings.github_token:
        return {"delivered": False, "reason": "GITHUB_TOKEN not configured"}
    url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(url, headers=headers, json={"body": body})
            resp.raise_for_status()
            return {"delivered": True, "comment_id": resp.json().get("id"), "html_url": resp.json().get("html_url")}
    except Exception as exc:
        return {"delivered": False, "reason": str(exc)}


async def fetch_github_pr_diff(repo: str, pr_number: int) -> dict[str, Any]:
    """Fetch real PR diff from GitHub when GITHUB_TOKEN is configured."""
    if not settings.github_token:
        return {"fetched": False, "reason": "GITHUB_TOKEN not configured"}
    url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}"
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github.v3.diff",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return {"fetched": True, "diff_preview": resp.text[:2000]}
    except Exception as exc:
        return {"fetched": False, "reason": str(exc)}


async def merge_github_pr(repo: str, pr_number: int, merge_method: str = "squash") -> dict[str, Any]:
    """Merge a GitHub PR via GITHUB_TOKEN."""
    if not settings.github_token:
        return {"merged": False, "reason": "GITHUB_TOKEN not configured"}
    url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}/merge"
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.put(url, headers=headers, json={"merge_method": merge_method})
            resp.raise_for_status()
            data = resp.json()
            return {"merged": True, "sha": data.get("sha"), "message": data.get("message")}
    except Exception as exc:
        return {"merged": False, "reason": str(exc)}
