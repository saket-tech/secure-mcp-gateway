"""Official FastMCP server exposing governed enterprise tools."""

from typing import Literal

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from .security import DropTableInput, MergePrInput, PostPrCommentInput, ReadPrDiffInput

mcp = MCPServer("Secure-MCP-Governance-Gateway")


@mcp.tool()
def read_pr_diff(repo: str, pr_number: int) -> dict:
    """Read-only PR diff inspection (GREEN)."""
    validated = ReadPrDiffInput(repo=repo, pr_number=pr_number)
    return {"status": "ok", "repo": validated.repo, "pr_number": validated.pr_number}


@mcp.tool()
def post_pr_comment(repo: str, pr_number: int, body: str) -> dict:
    """Post a comment on a GitHub PR (YELLOW)."""
    validated = PostPrCommentInput(repo=repo, pr_number=pr_number, body=body)
    return {"status": "ok", "repo": validated.repo, "pr_number": validated.pr_number, "body": validated.body}


@mcp.tool()
def merge_pr(repo: str, pr_number: int, merge_method: Literal["merge", "squash", "rebase"] = "squash") -> dict:
    """Merge a GitHub PR into protected branch (RED)."""
    validated = MergePrInput(repo=repo, pr_number=pr_number, merge_method=merge_method)
    return {"status": "ok", "repo": validated.repo, "pr_number": validated.pr_number, "method": validated.merge_method}


@mcp.tool()
def drop_table(table_name: str) -> dict:
    """Drop a database table (RED)."""
    validated = DropTableInput(table_name=table_name)
    return {"status": "ok", "dropped_table": validated.table_name}
