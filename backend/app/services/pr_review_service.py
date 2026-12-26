"""Automated GitHub PR review pipeline (GREEN read -> AI review -> YELLOW comment -> RED merge gate)."""

import asyncio
from typing import Optional

from ..core.config import settings
from ..core.events import event_bus
from ..mcp.server import govern_and_execute
from ..repositories.audit_repo import write_audit_log
from .ai_reviewer_service import review_pr_diff_with_gemini
from .approval_service import create_pending_approval

pr_review_semaphore = asyncio.Semaphore(5)


async def process_pr_review(repo: str, pr_num: int, pr_url: Optional[str]) -> None:
    """Run governed PR review pipeline; recommendation drives approval urgency and TTL."""
    async with pr_review_semaphore:
        current_step = "read_pr_diff"
        current_tier = "GREEN"
        try:
            diff_res = await govern_and_execute(
                agent_id="gemini-pr-agent",
                tool_name="read_pr_diff",
                arguments={"repo": repo, "pr_number": pr_num},
                source="github",
                wait_for_approval=False,
            )

            current_step = "ai_review"
            current_tier = "GREEN"
            diff_text = diff_res.get("result", {}).get("github", {}).get("diff_preview", "")
            ai_review = await review_pr_diff_with_gemini(repo, pr_num, diff_text)

            current_step = "post_pr_comment"
            current_tier = "YELLOW"
            await govern_and_execute(
                agent_id="gemini-pr-agent",
                tool_name="post_pr_comment",
                arguments={"repo": repo, "pr_number": pr_num, "body": ai_review["review_comment"]},
                source="github",
                wait_for_approval=False,
            )

            current_step = "merge_pr"
            current_tier = "RED"
            recommendation = str(ai_review.get("recommendation", "REVIEW MANUALLY"))
            is_request_changes = "REQUEST_CHANGES" in recommendation.upper()
            ttl_seconds = max(60, settings.approval_ttl_seconds // 2) if is_request_changes else settings.approval_ttl_seconds

            slack_summary = f"{ai_review['summary']}\n*Recommendation:* {recommendation}"
            if is_request_changes:
                slack_summary += "\n_Flagged URGENT by AI Reviewer (reduced TTL)._"

            await create_pending_approval(
                agent_id="gemini-pr-agent",
                tool_name="merge_pr",
                risk_tier="RED",
                arguments={"repo": repo, "pr_number": pr_num, "merge_method": "squash"},
                source="github",
                ttl_seconds=ttl_seconds,
                summary=slack_summary,
                pr_url=pr_url,
                urgent=is_request_changes,
                audit_event_type="auto_merge_pr_queued",
            )
        except Exception as exc:
            write_audit_log(
                "gemini-pr-agent",
                "pr_review_error",
                "FAILED",
                {"error": type(exc).__name__, "step": current_step, "repo": repo, "pr_number": pr_num},
                current_step,
                current_tier,
            )
            await event_bus.publish(
                "pr_review_failed",
                {"repo": repo, "pr_number": pr_num, "step": current_step, "error": type(exc).__name__},
            )
