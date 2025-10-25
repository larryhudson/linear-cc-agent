# Linear Agent + GitHub App + Claude Code Integration Design Document

## Overview

This document outlines the architecture for a system that integrates Linear Agent with GitHub App and Claude Code to automatically resolve Linear issues by writing code, creating pull requests, and responding to CI/CD feedback and code reviews.

## System Architecture

### Components

1. **FastAPI Backend Server**
   - Handles webhooks from Linear and GitHub
   - Manages OAuth flows for Linear Agent and GitHub App
   - Orchestrates Claude Code sessions
   - Stores session state and conversation history

2. **Linear Agent Integration**
   - OAuth app with `actor=app`, `app:assignable`, and `app:mentionable` scopes
   - Receives AgentSession webhooks when assigned issues
   - Emits AgentActivity updates to Linear

3. **GitHub App Integration**
   - OAuth app with required permissions:
     - Contents: Read & Write (for cloning and pushing)
     - Pull Requests: Read & Write (for creating PRs and commenting)
     - Checks: Read (for receiving check run status)
   - Receives webhooks for check runs and PR reviews

4. **Claude Code Integration**
   - Uses Claude Agent SDK (Python)
   - Runs in isolated working directories per Linear issue
   - Manages git operations and code changes

### Data Flow

```
Linear Issue Assignment
    ↓
Linear Webhook (AgentSessionEvent: created)
    ↓
FastAPI Server
    ↓
1. Clone GitHub repo to working directory
2. Create new git branch
3. Start Claude Code session with issue context
    ↓
Claude Code works on issue
    ↓
4. Push branch to GitHub
5. Create Pull Request
    ↓
GitHub PR created
    ↓
(Two possible paths from here)

Path A: CI/CD Failure
    ↓
GitHub Webhook (check_run: completed, conclusion: failure)
    ↓
FastAPI Server
    ↓
Resume Claude Code session with failure details
    ↓
Claude Code fixes issues and re-pushes

Path B: PR Review Comments
    ↓
GitHub Webhook (pull_request_review: submitted)
    ↓
FastAPI Server
    ↓
Resume Claude Code session with review feedback
    ↓
Claude Code addresses feedback and re-pushes
```

## Implementation Details

### 1. FastAPI Server Structure

```
project/
├── app/
│   ├── main.py                 # FastAPI app initialization
│   ├── config.py               # Configuration and environment variables
│   ├── models.py               # Pydantic models for webhooks
│   ├── database.py             # Session storage (SQLite or PostgreSQL)
│   ├── routers/
│   │   ├── linear_webhooks.py  # Linear webhook handlers
│   │   ├── github_webhooks.py  # GitHub webhook handlers
│   │   └── oauth.py            # OAuth flows for Linear & GitHub
│   ├── services/
│   │   ├── linear_service.py   # Linear API client
│   │   ├── github_service.py   # GitHub API client
│   │   └── claude_service.py   # Claude Code orchestration
│   └── utils/
│       ├── git_operations.py   # Git clone/branch/push operations
│       └── session_manager.py  # Manage Claude Code sessions
├── working_dirs/               # Isolated directories for each issue
├── requirements.txt
└── .env
```

### 2. Database Schema

```python
# Simple schema for tracking sessions
Sessions:
- id: UUID (primary key)
- linear_issue_id: String
- linear_agent_session_id: String
- github_repo: String
- github_branch: String
- github_pr_number: Integer (nullable)
- working_directory: String
- claude_session_state: JSON  # Store Claude Code conversation history
- status: Enum (working, waiting_for_ci, waiting_for_review, completed, failed)
- created_at: DateTime
- updated_at: DateTime
```

### 3. Linear Agent Integration

#### OAuth Setup
```python
# Linear OAuth configuration
LINEAR_CLIENT_ID = os.getenv("LINEAR_CLIENT_ID")
LINEAR_CLIENT_SECRET = os.getenv("LINEAR_CLIENT_SECRET")
LINEAR_WEBHOOK_SECRET = os.getenv("LINEAR_WEBHOOK_SECRET")

# OAuth authorization URL with actor=app
AUTH_URL = (
    "https://linear.app/oauth/authorize?"
    f"client_id={LINEAR_CLIENT_ID}&"
    "redirect_uri=https://your-app.com/oauth/linear/callback&"
    "scope=read,write,issues:create,app:assignable,app:mentionable&"
    "actor=app"
)
```

#### Webhook Handler
```python
@router.post("/webhooks/linear")
async def handle_linear_webhook(request: Request, db: Session):
    payload = await request.json()

    # Verify webhook signature
    verify_linear_webhook_signature(request.headers, payload)

    if payload["type"] == "AgentSessionEvent":
        if payload["action"] == "created":
            # New issue assigned to agent
            await handle_agent_session_created(payload, db)
        elif payload["action"] == "prompted":
            # User sent follow-up message
            await handle_agent_session_prompted(payload, db)

    return {"status": "ok"}
```

#### AgentActivity Emission
```python
async def emit_agent_activity(
    linear_client: LinearClient,
    agent_session_id: str,
    activity_type: str,
    content: dict
):
    """Emit AgentActivity to Linear"""
    await linear_client.create_agent_activity(
        agent_session_id=agent_session_id,
        content={
            "type": activity_type,  # thought, action, elicitation, response, error
            **content
        }
    )
```

### 4. GitHub App Integration

#### OAuth Setup
```python
# GitHub App configuration
GITHUB_APP_ID = os.getenv("GITHUB_APP_ID")
GITHUB_APP_PRIVATE_KEY = os.getenv("GITHUB_APP_PRIVATE_KEY")
GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

# Required permissions:
# - Contents: Read & Write
# - Pull Requests: Read & Write
# - Checks: Read
#
# Subscribed webhook events:
# - pull_request
# - pull_request_review
# - check_run
```

#### Webhook Handlers
```python
@router.post("/webhooks/github")
async def handle_github_webhook(request: Request, db: Session):
    payload = await request.json()
    event_type = request.headers.get("X-GitHub-Event")

    # Verify webhook signature
    verify_github_webhook_signature(request.headers, await request.body())

    if event_type == "check_run" and payload["action"] == "completed":
        if payload["check_run"]["conclusion"] == "failure":
            await handle_check_run_failure(payload, db)

    elif event_type == "pull_request_review" and payload["action"] == "submitted":
        await handle_pr_review(payload, db)

    return {"status": "ok"}
```

#### GitHub API Operations
```python
async def clone_repository(
    github_client: GithubClient,
    repo_full_name: str,
    working_dir: str,
    access_token: str
):
    """Clone repository using GitHub App installation token"""
    clone_url = f"https://x-access-token:{access_token}@github.com/{repo_full_name}.git"
    await run_git_command(["git", "clone", clone_url, working_dir])

async def create_pull_request(
    github_client: GithubClient,
    repo_full_name: str,
    title: str,
    body: str,
    head_branch: str,
    base_branch: str = "main"
):
    """Create a pull request"""
    return await github_client.create_pr(
        repo=repo_full_name,
        title=title,
        body=body,
        head=head_branch,
        base=base_branch
    )
```

### 5. Claude Code Integration

#### Basic Setup
```python
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

async def start_claude_session(
    issue_description: str,
    working_directory: str,
    session_id: str
) -> dict:
    """Initialize Claude Code session for an issue"""

    options = ClaudeAgentOptions(
        cwd=working_directory,
        system_prompt=(
            "You are a software engineering agent. You have been assigned a Linear issue "
            "to resolve. You should:\n"
            "1. Understand the issue requirements\n"
            "2. Make necessary code changes\n"
            "3. Test your changes\n"
            "4. Commit and push your changes when ready\n"
            "You have access to bash, file operations, and can run tests."
        ),
        allowed_tools=["Bash", "Read", "Write", "Edit"],
        permission_mode="acceptAll"  # Or "acceptEdits" for more control
    )

    async with ClaudeSDKClient(options=options) as client:
        # Initial query with issue description
        await client.query(
            f"Please resolve this Linear issue:\n\n{issue_description}\n\n"
            "After making your changes, use git to commit and push to the current branch."
        )

        # Collect responses
        conversation_history = []
        async for message in client.receive_response():
            conversation_history.append(message)
            # You can also stream updates to Linear here

        return {
            "session_id": session_id,
            "conversation_history": conversation_history
        }
```

#### Continuing Session (for CI failures or review comments)
```python
async def continue_claude_session(
    session_data: dict,
    new_context: str,
    working_directory: str
):
    """Resume Claude Code session with new context"""

    options = ClaudeAgentOptions(
        cwd=working_directory,
        # Restore previous system prompt
        system_prompt=session_data.get("system_prompt"),
        allowed_tools=["Bash", "Read", "Write", "Edit"],
        permission_mode="acceptAll"
    )

    async with ClaudeSDKClient(options=options) as client:
        # Restore conversation history
        # Note: The SDK handles session management internally

        # Send new context
        await client.query(new_context)

        conversation_history = []
        async for message in client.receive_response():
            conversation_history.append(message)

        return conversation_history
```

### 6. Complete Workflow Implementation

#### Step 1: Handle Linear Issue Assignment
```python
async def handle_agent_session_created(payload: dict, db: Session):
    agent_session_id = payload["data"]["agentSession"]["id"]
    issue = payload["data"]["agentSession"]["issue"]
    issue_id = issue["id"]
    issue_title = issue["title"]
    issue_description = issue["description"]

    # Emit initial "thinking" activity to Linear
    await emit_agent_activity(
        linear_client,
        agent_session_id,
        "thought",
        {"body": "Starting to work on this issue. Cloning the repository..."}
    )

    # Get GitHub repo from Linear issue custom field or team settings
    github_repo = get_github_repo_for_issue(issue)

    # Create working directory
    working_dir = f"./working_dirs/{issue_id}"
    os.makedirs(working_dir, exist_ok=True)

    # Generate branch name
    branch_name = f"linear-{issue_id}-{sanitize(issue_title)}"

    # Clone repository
    github_token = get_github_installation_token()
    await clone_repository(github_client, github_repo, working_dir, github_token)

    # Create new branch
    await run_git_command(["git", "checkout", "-b", branch_name], cwd=working_dir)

    # Create session record
    session = Session(
        linear_issue_id=issue_id,
        linear_agent_session_id=agent_session_id,
        github_repo=github_repo,
        github_branch=branch_name,
        working_directory=working_dir,
        status="working"
    )
    db.add(session)
    db.commit()

    # Emit action activity
    await emit_agent_activity(
        linear_client,
        agent_session_id,
        "action",
        {
            "action": "Cloned repository",
            "parameter": github_repo,
            "result": f"Created branch: {branch_name}"
        }
    )

    # Start Claude Code session
    await emit_agent_activity(
        linear_client,
        agent_session_id,
        "thought",
        {"body": "Analyzing the issue and making necessary code changes..."}
    )

    # Run Claude Code
    claude_result = await start_claude_session(
        issue_description=f"Title: {issue_title}\n\nDescription: {issue_description}",
        working_directory=working_dir,
        session_id=str(session.id)
    )

    # Push branch
    await run_git_command(
        ["git", "push", "-u", "origin", branch_name],
        cwd=working_dir,
        env={"GIT_ASKPASS": "echo", "GIT_USERNAME": "x-access-token", "GIT_PASSWORD": github_token}
    )

    # Create PR
    pr = await create_pull_request(
        github_client,
        github_repo,
        title=f"Fix: {issue_title}",
        body=f"This PR addresses Linear issue: {issue_title}\n\n{issue_description}\n\nAuto-generated by Linear Agent",
        head_branch=branch_name,
        base_branch="main"
    )

    session.github_pr_number = pr["number"]
    session.status = "waiting_for_ci"
    session.claude_session_state = claude_result
    db.commit()

    # Emit final response
    await emit_agent_activity(
        linear_client,
        agent_session_id,
        "response",
        {
            "body": f"I've created pull request #{pr['number']} with the proposed changes. "
                    f"Waiting for CI/CD checks to complete.\n\n[View PR]({pr['html_url']})"
        }
    )
```

#### Step 2: Handle CI/CD Failure
```python
async def handle_check_run_failure(payload: dict, db: Session):
    pr_number = payload["check_run"]["pull_requests"][0]["number"]
    repo_full_name = payload["repository"]["full_name"]

    # Find session by PR number
    session = db.query(Session).filter_by(
        github_repo=repo_full_name,
        github_pr_number=pr_number
    ).first()

    if not session:
        return

    check_run = payload["check_run"]
    failure_details = (
        f"CI/CD Check Failed: {check_run['name']}\n"
        f"Conclusion: {check_run['conclusion']}\n"
        f"Details URL: {check_run['details_url']}\n\n"
        f"Please review the failure and fix the issues."
    )

    # Emit to Linear
    await emit_agent_activity(
        linear_client,
        session.linear_agent_session_id,
        "thought",
        {"body": f"CI/CD checks failed. Analyzing the failure and fixing issues..."}
    )

    # Continue Claude session with failure context
    await continue_claude_session(
        session_data=session.claude_session_state,
        new_context=failure_details,
        working_directory=session.working_directory
    )

    # Push fixes
    await run_git_command(
        ["git", "push"],
        cwd=session.working_directory,
        env=get_git_env_with_token()
    )

    # Emit response
    await emit_agent_activity(
        linear_client,
        session.linear_agent_session_id,
        "response",
        {"body": "I've pushed fixes for the CI/CD failures. Waiting for checks to complete again."}
    )
```

#### Step 3: Handle PR Review Comments
```python
async def handle_pr_review(payload: dict, db: Session):
    pr_number = payload["pull_request"]["number"]
    repo_full_name = payload["repository"]["full_name"]
    review = payload["review"]

    # Find session
    session = db.query(Session).filter_by(
        github_repo=repo_full_name,
        github_pr_number=pr_number
    ).first()

    if not session:
        return

    review_context = (
        f"Code Review Received:\n"
        f"Reviewer: {review['user']['login']}\n"
        f"State: {review['state']}\n"
        f"Comment: {review['body']}\n\n"
        "Please address the review comments and update the PR."
    )

    # Emit to Linear
    await emit_agent_activity(
        linear_client,
        session.linear_agent_session_id,
        "thought",
        {"body": "Received code review feedback. Addressing comments..."}
    )

    # Continue Claude session
    await continue_claude_session(
        session_data=session.claude_session_state,
        new_context=review_context,
        working_directory=session.working_directory
    )

    # Push changes
    await run_git_command(
        ["git", "push"],
        cwd=session.working_directory,
        env=get_git_env_with_token()
    )

    # Post comment on PR
    await github_client.create_pr_comment(
        repo=repo_full_name,
        pr_number=pr_number,
        body="I've addressed your review comments. Please take another look!"
    )

    # Emit response
    await emit_agent_activity(
        linear_client,
        session.linear_agent_session_id,
        "response",
        {"body": f"I've addressed the review comments and updated the PR."}
    )
```

## Configuration

### Environment Variables
```bash
# Linear
LINEAR_CLIENT_ID=your_linear_client_id
LINEAR_CLIENT_SECRET=your_linear_client_secret
LINEAR_WEBHOOK_SECRET=your_linear_webhook_secret

# GitHub
GITHUB_APP_ID=your_github_app_id
GITHUB_APP_PRIVATE_KEY=your_github_private_key_path
GITHUB_WEBHOOK_SECRET=your_github_webhook_secret

# Claude
ANTHROPIC_API_KEY=your_anthropic_api_key

# Server
SERVER_URL=https://your-server.com
DATABASE_URL=sqlite:///./sessions.db  # or postgresql://...
```

### Required Dependencies
```txt
fastapi==0.115.0
uvicorn[standard]==0.32.0
pydantic==2.9.0
httpx==0.27.0
python-jose[cryptography]==3.3.0
sqlalchemy==2.0.35
claude-agent-sdk==0.1.4
PyGithub==2.4.0
gitpython==3.1.43
```

## Deployment Considerations

### 1. Server Requirements
- Public HTTPS endpoint for webhooks
- Sufficient disk space for working directories
- Python 3.10+ runtime
- Node.js 18+ (required by Claude Code CLI)

### 2. Security
- Verify all webhook signatures
- Store secrets securely (use environment variables or secret management service)
- Rotate GitHub App tokens regularly
- Limit Claude Code tool permissions appropriately

### 3. Scaling
- Use task queue (Celery/Redis) for async processing
- Clean up old working directories periodically
- Consider using separate workers for Claude Code sessions
- Use PostgreSQL instead of SQLite for production

### 4. Monitoring
- Log all webhook events
- Track Claude Code session outcomes
- Monitor API rate limits (Linear, GitHub, Anthropic)
- Set up alerts for failed sessions

### 5. Error Handling
- Implement retry logic for failed API calls
- Handle timeout scenarios for long-running Claude sessions
- Gracefully handle edge cases (deleted PRs, closed issues)
- Store partial progress to allow manual intervention

## Simplest Possible Implementation Notes

For the absolute simplest version:

1. **Skip OAuth flows** - Use hardcoded tokens for development
2. **Single repository** - Configure one GitHub repo instead of supporting multiple
3. **In-memory state** - Use Python dictionaries instead of database for sessions
4. **No cleanup** - Keep working directories indefinitely
5. **Minimal error handling** - Focus on happy path only
6. **Local development** - Use ngrok for webhook forwarding during development

This would reduce the implementation to:
- `main.py` (~200 lines): FastAPI app with webhook endpoints
- `claude_service.py` (~100 lines): Claude Code wrapper
- `git_utils.py` (~50 lines): Git operations
- Total: ~350 lines of code for MVP

## Future Enhancements

- Support for multiple GitHub repositories per workspace
- Configurable code review requirements before auto-pushing
- Integration with Linear's issue status workflow
- Support for multi-file changes and refactoring
- Automatic unit test generation
- Integration with Linear Projects and Cycles
- Support for GitHub Actions workflows
- Slack notifications for agent activities
