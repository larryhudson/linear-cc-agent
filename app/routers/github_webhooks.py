"""GitHub webhook handlers."""

import asyncio

from fastapi import APIRouter, HTTPException, Request

from app.claude_service import ClaudeService
from app.git_utils import commit_changes, push_branch
from app.session_manager import get_session_manager

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# Keep track of background tasks
_background_tasks = set()

# Configuration
GITHUB_TOKEN = ""  # Will be set from environment


@router.post("/github")
async def handle_github_webhook(request: Request):
    """Handle GitHub webhook events."""
    try:
        payload = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e!s}") from e

    event_type = request.headers.get("X-GitHub-Event", "")

    # Handle check run failures
    if event_type == "check_run":
        action = payload.get("action")
        if action == "completed":
            check_run = payload.get("check_run", {})
            if check_run.get("conclusion") == "failure":
                task = asyncio.create_task(_handle_check_run_failure(payload))
                _background_tasks.add(task)
                task.add_done_callback(_background_tasks.discard)
        return {"status": "ok", "message": "Check run event processed"}

    # Handle PR reviews
    elif event_type == "pull_request_review":
        action = payload.get("action")
        if action == "submitted":
            review = payload.get("review", {})
            if review.get("state") in ["changes_requested", "commented"]:
                task = asyncio.create_task(_handle_pr_review(payload))
                _background_tasks.add(task)
                task.add_done_callback(_background_tasks.discard)
        return {"status": "ok", "message": "PR review event processed"}

    return {"status": "ok", "message": f"Ignored event type: {event_type}"}


async def _handle_check_run_failure(payload: dict) -> None:
    """Handle CI/CD check run failure."""
    try:
        check_run = payload.get("check_run", {})
        check_name = check_run.get("name", "Unknown")
        details_url = check_run.get("details_url")

        # Get PR number from check_run
        pull_requests = check_run.get("pull_requests", [])
        if not pull_requests:
            print(f"No PR info in check run: {check_name}")
            return

        pr_number = pull_requests[0].get("number")
        repo_full_name = payload.get("repository", {}).get("full_name", "")

        if not pr_number or not repo_full_name:
            print("Missing PR or repo info")
            return

        # Find session
        session_manager = get_session_manager()
        session = session_manager.get_session_by_pr_number(repo_full_name, pr_number)

        if not session:
            print(f"No session found for PR {pr_number}")
            return

        print(f"[{session.linear_issue_id}] Handling check run failure: {check_name}")

        # Context for Claude
        failure_context = (
            f"CI/CD check failed: {check_name}\n"
            f"Details: {details_url}\n\n"
            f"Please review the failure and fix the issues."
        )

        # Run Claude session
        claude_service = ClaudeService()
        await claude_service.continue_session(
            working_directory=session.working_directory,
            session_id=session.id,
            new_context=failure_context,
        )

        # Commit and push fixes
        success, message = await commit_changes(
            session.working_directory,
            f"Fix CI/CD failures for {check_name}",
        )
        if not success:
            print(f"Commit failed: {message}")
            return

        success, message = await push_branch(
            session.working_directory,
            session.github_branch,
            GITHUB_TOKEN,
        )
        if not success:
            print(f"Push failed: {message}")
            return

        print(f"[{session.linear_issue_id}] Fixes pushed for CI failure")

    except Exception as e:
        print(f"Error handling check run failure: {e!s}")


async def _handle_pr_review(payload: dict) -> None:
    """Handle PR review comments."""
    try:
        review = payload.get("review", {})
        reviewer = review.get("user", {}).get("login", "Unknown")
        review_state = review.get("state")
        review_body = review.get("body", "")

        pr_number = payload.get("pull_request", {}).get("number")
        repo_full_name = payload.get("repository", {}).get("full_name", "")

        if not pr_number or not repo_full_name:
            print("Missing PR or repo info")
            return

        # Find session
        session_manager = get_session_manager()
        session = session_manager.get_session_by_pr_number(repo_full_name, pr_number)

        if not session:
            print(f"No session found for PR {pr_number}")
            return

        print(f"[{session.linear_issue_id}] Handling review from {reviewer}: {review_state}")

        # Context for Claude
        review_context = (
            f"Code Review Feedback:\n"
            f"Reviewer: {reviewer}\n"
            f"State: {review_state}\n"
            f"Comment: {review_body}\n\n"
            f"Please address the review comments and update the PR."
        )

        # Run Claude session
        claude_service = ClaudeService()
        await claude_service.continue_session(
            working_directory=session.working_directory,
            session_id=session.id,
            new_context=review_context,
        )

        # Commit and push changes
        success, message = await commit_changes(
            session.working_directory,
            f"Address review feedback from {reviewer}",
        )
        if not success:
            print(f"Commit failed: {message}")
            return

        success, message = await push_branch(
            session.working_directory,
            session.github_branch,
            GITHUB_TOKEN,
        )
        if not success:
            print(f"Push failed: {message}")
            return

        print(f"[{session.linear_issue_id}] Review feedback addressed and pushed")

    except Exception as e:
        print(f"Error handling PR review: {e!s}")
