"""Lightweight Gemini PR Review Agent for automated GREEN -> YELLOW -> RED governance."""

import json
from typing import Any

import httpx

from .config import settings

GEMINI_MODELS = ("gemini-flash-latest", "gemini-flash-lite-latest")


async def review_pr_diff_with_gemini(repo: str, pr_number: int, diff_text: str) -> dict[str, Any]:
    """Summarize a PR diff and generate a review comment + merge recommendation."""
    if not settings.gemini_api_key:
        return {
            "summary": f"PR #{pr_number} on {repo} (GEMINI_API_KEY not set).",
            "recommendation": "REVIEW MANUALLY",
            "review_comment": f"[MCP AI Reviewer] Diff fetched for PR #{pr_number}. Set GEMINI_API_KEY for full AI analysis.",
        }

    prompt = (
        "You are a senior software engineer reviewing a GitHub Pull Request.\n"
        "Respond ONLY with valid JSON containing 3 keys: "
        '"summary" (2 concise bullet points describing what changed in the code), '
        '"recommendation" ("APPROVE" or "REQUEST_CHANGES" with 1-sentence reason), '
        '"review_comment" (concise, helpful GitHub PR review comment).\n\n'
        f"Repo: {repo} | PR #{pr_number}\nDiff:\n{diff_text[:3000]}"
    )

    last_err = "unknown error"
    async with httpx.AsyncClient(timeout=10.0) as client:
        for model in GEMINI_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.gemini_api_key}"
            try:
                resp = await client.post(
                    url,
                    json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                )
                resp.raise_for_status()
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_text)
                return {
                    "summary": parsed.get("summary", "No summary provided."),
                    "recommendation": parsed.get("recommendation", "REVIEW MANUALLY"),
                    "review_comment": parsed.get("review_comment", "Reviewed by Gemini MCP Agent."),
                }
            except httpx.HTTPStatusError as exc:
                last_err = f"HTTP {exc.response.status_code}"
            except Exception as exc:
                last_err = type(exc).__name__

    return {
        "summary": f"PR #{pr_number} on {repo} (AI review unavailable: {last_err}).",
        "recommendation": "REVIEW MANUALLY",
        "review_comment": f"[MCP AI Reviewer] Automated review unavailable ({last_err}).",
    }
