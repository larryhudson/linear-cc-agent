"""Pydantic models for webhook payloads and internal data structures."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# Linear Webhook Models
class LinearIssue(BaseModel):
    """Linear issue data from webhook."""

    id: str
    title: str
    description: str | None = None
    identifier: str  # e.g., "PROJ-1"


class LinearAgentSession(BaseModel):
    """Linear agent session data."""

    id: str
    issue: LinearIssue


class LinearAgentSessionEvent(BaseModel):
    """Linear webhook event for agent session."""

    type: str  # "AgentSessionEvent"
    action: str  # "created", "prompted", etc.
    data: dict[str, Any]

    class Config:
        extra = "allow"


# GitHub Webhook Models
class GitHubRepository(BaseModel):
    """GitHub repository information."""

    full_name: str
    name: str
    owner: dict[str, Any]


class GitHubCheckRun(BaseModel):
    """GitHub check run data."""

    id: int
    name: str
    conclusion: str | None = None  # "success", "failure", etc.
    status: str  # "queued", "in_progress", "completed"
    details_url: str | None = None
    pull_requests: list[dict[str, Any]] = Field(default_factory=list)


class GitHubCheckRunEvent(BaseModel):
    """GitHub webhook for check run completion."""

    action: str  # "created", "completed", etc.
    check_run: GitHubCheckRun
    repository: GitHubRepository


class GitHubPullRequest(BaseModel):
    """GitHub pull request data."""

    number: int
    title: str
    body: str | None = None
    head: dict[str, Any]  # Contains 'ref' (branch name)
    base: dict[str, Any]  # Contains 'ref' (base branch)
    html_url: str


class GitHubReview(BaseModel):
    """GitHub pull request review."""

    id: int
    state: str  # "approved", "commented", "changes_requested"
    body: str | None = None
    user: dict[str, Any]


class GitHubPullRequestReviewEvent(BaseModel):
    """GitHub webhook for PR review."""

    action: str
    review: GitHubReview
    pull_request: GitHubPullRequest
    repository: GitHubRepository


# Internal Session Models
class SessionStatus(str, Enum):
    """Status of an agent session."""

    WORKING = "working"
    WAITING_FOR_CI = "waiting_for_ci"
    WAITING_FOR_REVIEW = "waiting_for_review"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentSession(BaseModel):
    """Internal representation of an agent session."""

    id: str
    linear_issue_id: str
    linear_agent_session_id: str
    github_repo: str
    github_branch: str
    github_pr_number: int | None = None
    working_directory: str
    status: SessionStatus = SessionStatus.WORKING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    conversation_history: list[dict[str, Any]] = Field(default_factory=list)

    class Config:
        use_enum_values = True
