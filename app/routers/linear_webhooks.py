"""Linear webhook handlers."""

import asyncio
import os

from fastapi import APIRouter, HTTPException, Request

from app.claude_service import ClaudeService
from app.git_utils import clone_repository, commit_changes, create_branch, push_branch
from app.models import SessionStatus
from app.session_manager import get_session_manager

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# Keep track of background tasks
_background_tasks = set()

# Configuration (hardcoded for MVP)
GITHUB_REPO = os.getenv("GITHUB_REPO", "owner/repo")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
WORKING_DIRS_BASE = "./working_dirs"


def sanitize_branch_name(text: str) -> str:
    """Sanitize text for use as git branch name."""
    # Replace spaces and special characters with hyphens
    sanitized = text.lower().replace(" ", "-").replace("_", "-")
    # Remove non-alphanumeric characters except hyphens
    sanitized = "".join(c if c.isalnum() or c == "-" else "" for c in sanitized)
    # Remove leading/trailing hyphens
    sanitized = sanitized.strip("-")
    # Limit length
    return sanitized[:50]


@router.post("/linear")
async def handle_linear_webhook(request: Request):
    """Handle Linear webhook events."""
    try:
        payload = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e!s}") from e

    event_type = payload.get("type")
    action = payload.get("action")

    # We're only interested in AgentSessionEvent with "created" action
    if event_type != "AgentSessionEvent" or action != "created":
        return {"status": "ok", "message": f"Ignored event: {event_type}/{action}"}

    try:
        # Extract issue and session data
        data = payload.get("data", {})
        agent_session = data.get("agentSession", {})
        issue = agent_session.get("issue", {})

        agent_session_id = agent_session.get("id")
        issue_id = issue.get("id")
        issue_title = issue.get("title", "Untitled")
        issue_description = issue.get("description", "No description provided")
        issue_identifier = issue.get("identifier", "UNKNOWN")

        if not agent_session_id or not issue_id:
            raise ValueError("Missing agent_session_id or issue_id")

        # Create session
        session_manager = get_session_manager()

        # Generate branch name
        branch_name = f"linear-{issue_identifier.lower()}-{sanitize_branch_name(issue_title)}"

        # Create working directory
        working_dir = f"{WORKING_DIRS_BASE}/{issue_id}"

        # Create session record
        session = session_manager.create_session(
            linear_issue_id=issue_id,
            linear_agent_session_id=agent_session_id,
            github_repo=GITHUB_REPO,
            github_branch=branch_name,
            working_directory=working_dir,
        )

        # Run the workflow asynchronously
        task = asyncio.create_task(
            _process_issue(
                session_id=session.id,
                issue_id=issue_id,
                issue_title=issue_title,
                issue_description=issue_description,
                issue_identifier=issue_identifier,
                branch_name=branch_name,
                working_dir=working_dir,
            )
        )
        # Keep reference to task to prevent it from being garbage collected
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

        return {
            "status": "ok",
            "message": f"Processing issue {issue_identifier}",
            "session_id": session.id,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing webhook: {e!s}") from e


async def _process_issue(
    session_id: str,
    issue_id: str,
    issue_title: str,
    issue_description: str,
    issue_identifier: str,
    branch_name: str,
    working_dir: str,
) -> None:
    """Process a Linear issue asynchronously."""
    session_manager = get_session_manager()

    try:
        print(f"[{issue_identifier}] Starting to process issue: {issue_title}")

        # Step 1: Clone repository
        print(f"[{issue_identifier}] Cloning repository...")
        success, message = await clone_repository(GITHUB_REPO, working_dir, GITHUB_TOKEN)
        if not success:
            print(f"[{issue_identifier}] Clone failed: {message}")
            session_manager.update_session_status(session_id, SessionStatus.FAILED)
            return

        # Step 2: Create branch
        print(f"[{issue_identifier}] Creating branch: {branch_name}")
        success, message = await create_branch(working_dir, branch_name)
        if not success:
            print(f"[{issue_identifier}] Branch creation failed: {message}")
            session_manager.update_session_status(session_id, SessionStatus.FAILED)
            return

        # Step 3: Run Claude Code session
        print(f"[{issue_identifier}] Starting Claude Code session...")
        claude_service = ClaudeService()
        claude_result = await claude_service.start_session(
            issue_description=f"Title: {issue_title}\n\nDescription: {issue_description}",
            working_directory=working_dir,
            session_id=session_id,
        )

        # Update conversation history
        session_manager.add_conversation_message(
            session_id,
            {
                "type": "claude_result",
                "data": claude_result,
            },
        )

        # Step 4: Commit and push changes
        print(f"[{issue_identifier}] Committing changes...")
        success, message = await commit_changes(
            working_dir,
            f"Fix: {issue_title} (Linear: {issue_identifier})",
        )
        if not success:
            print(f"[{issue_identifier}] Commit failed: {message}")
            # Continue anyway - maybe there are no changes

        print(f"[{issue_identifier}] Pushing branch...")
        success, message = await push_branch(working_dir, branch_name, GITHUB_TOKEN)
        if not success:
            print(f"[{issue_identifier}] Push failed: {message}")
            session_manager.update_session_status(session_id, SessionStatus.FAILED)
            return

        # Step 5: Create PR (simplified - just mark as waiting for CI)
        print(f"[{issue_identifier}] PR creation would happen here")
        session_manager.update_session_status(session_id, SessionStatus.WAITING_FOR_CI)

        print(f"[{issue_identifier}] Issue processing complete!")

    except Exception as e:
        print(f"[{issue_identifier}] Error processing issue: {e!s}")
        session_manager.update_session_status(session_id, SessionStatus.FAILED)
