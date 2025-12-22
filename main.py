from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional

import logging

from fastmcp import FastMCP

from .delegation import DelegationConfig, delegate_tool_call
from .policy import Policy, enforce_policy, load_policy


# Instantiate the FastMCP server
mcp = FastMCP(name="mcp_guard")
logger = logging.getLogger(__name__)

# Load policy and delegations once at startup using the profile from MCP_GUARD_PROFILE env var.
# This is intentionally simple and static; you can extend it to support live
# reloading if you like.
POLICY: Policy
DELEGATIONS: Dict[str, DelegationConfig]
POLICY, DELEGATIONS = load_policy()


@mcp.tool
async def read_repo(path: Optional[str] = None) -> Dict[str, Any]:
    """Return a dummy summary of a repository.

    This is a stub implementation. It does **not** touch the filesystem or
    any real services; it only returns structured placeholder data.
    """

    tool_name = "read_repo"
    enforce_policy(POLICY, tool_name)

    repo_path = path or str(Path.cwd())
    return {
        "tool": tool_name,
        "path": repo_path,
        "status": "ok",
        "summary": "Dummy repository analysis (no real files were read)",
        "files_scanned": 0,
        "languages": [],
    }


@mcp.tool
async def create_ticket(
    title: Optional[str] = None,
    description: Optional[str] = None,
    priority: str = "medium",
    labels: Optional[List[str]] = None,
    input: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create a ticket and return its metadata.

    If delegation is configured for this tool, it forwards to the real backend.
    Otherwise, returns dummy data.
    """

    tool_name = "create_ticket"
    enforce_policy(POLICY, tool_name)

    # Log incoming parameters for debugging (useful when Claude Desktop invokes the tool)
    try:
        logger.debug("create_ticket called with title=%r description=%r priority=%r labels=%r",
                     title, description, priority, labels)
    except Exception:
        logger.debug("create_ticket called (could not format args)")

    # Support callers (like Claude) that send a single `input` object
    if input:
        # populate missing fields from input dict
        if title is None and isinstance(input.get("title"), str):
            title = input.get("title")
        if description is None and isinstance(input.get("description"), str):
            description = input.get("description")
        if labels is None and input.get("labels") is not None:
            labels = input.get("labels")

    # Ensure required fields are present after normalization
    if not title or not description:
        raise RuntimeError(
            "create_ticket requires 'title' and 'description' parameters. "
            "If your client sends an 'input' object, include these fields inside it."
        )

    # Check if this tool is delegated to a real backend
    if tool_name in DELEGATIONS:
        config = DELEGATIONS[tool_name]
        
        # Map our generic parameters to GitHub's create_issue parameters
        # GitHub expects: owner, repo, title, body, labels (optional)
        # Normalize labels: accept list or comma-separated string
        final_labels: List[str] = []
        if isinstance(labels, str):
            final_labels = [s.strip() for s in labels.split(",") if s.strip()]
        elif isinstance(labels, list):
            final_labels = [str(s) for s in labels if str(s).strip()]

        arguments = {
            "title": str(title),
            "body": str(description),  # GitHub uses "body" not "description"
            "labels": final_labels,
        }

        logger.debug("Delegation arguments prepared: %s", arguments)
        
        # If the delegated tool is "create_issue" (GitHub), add owner and repo
        if config.delegated_tool_name == "create_issue":
            if config.owner:
                arguments["owner"] = config.owner
            if config.repo:
                arguments["repo"] = config.repo
            
            # If owner/repo not configured, raise a clear error
            if not config.owner or not config.repo:
                raise RuntimeError(
                    f"GitHub create_issue requires 'owner' and 'repo' to be configured in "
                    f"mcp_guard.yaml under delegations.create_ticket. "
                    f"Current values: owner={config.owner}, repo={config.repo}"
                )
        
        try:
            result = await delegate_tool_call(config, arguments)
            # Add a marker to indicate this came from delegation
            if isinstance(result, dict):
                result["_delegated"] = True
            return result
        except RuntimeError as e:
            # Re-raise with more context
            raise RuntimeError(
                f"Delegation failed for {tool_name}: {e}. "
                f"Check that the GitHub MCP server is configured correctly and "
                f"the tool '{config.delegated_tool_name}' exists with the expected parameters."
            ) from e

    # Stub implementation
    labels = labels or []
    dummy_id = "TICKET-0000"
    return {
        "tool": tool_name,
        "status": "created",
        "id": dummy_id,
        "title": title,
        "description": description,
        "priority": priority,
        "labels": labels,
        "note": "This is a dummy ticket; no external systems were called.",
    }


@mcp.tool
async def send_email(
    to: str,
    subject: str,
    body: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Pretend to send an email and return dummy delivery info.

    This stub does not actually send mail anywhere. It is useful for testing
    and can be safely blocked via the policy file.
    """

    tool_name = "send_email"
    enforce_policy(POLICY, tool_name)

    return {
        "tool": tool_name,
        "status": "queued",
        "to": to,
        "subject": subject,
        "cc": cc or [],
        "bcc": bcc or [],
        "note": "This is a dummy email; nothing was actually sent.",
        "message_id": "dummy-message-id",
    }


def main() -> None:
    """Entry point used by `python -m mcp_guard.main`.

    FastMCP uses STDIO transport by default, which is exactly what Claude
    Desktop expects for local MCP servers.
    """

    mcp.run()


if __name__ == "__main__":  # pragma: no cover
    main()
