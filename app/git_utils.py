"""Git operations for cloning, branching, and pushing repositories."""

import os
import subprocess


async def run_git_command(command: list[str], cwd: str, env: dict | None = None) -> tuple[str, int]:
    """Run a git command and return output and exit code."""
    full_env = os.environ.copy()
    if env:
        full_env.update(env)

    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        env=full_env,
    )

    return result.stdout + result.stderr, result.returncode


async def clone_repository(repo_url: str, working_dir: str, access_token: str) -> tuple[bool, str]:
    """Clone a repository to working directory.

    Args:
        repo_url: Full GitHub repo URL (e.g., owner/repo)
        working_dir: Where to clone the repo
        access_token: GitHub access token for authentication

    Returns:
        Tuple of (success, message)
    """
    # Create parent directory if it doesn't exist
    os.makedirs(working_dir, exist_ok=True)

    # Format clone URL with token
    clone_url = f"https://x-access-token:{access_token}@github.com/{repo_url}.git"

    output, code = await run_git_command(["git", "clone", clone_url, working_dir], cwd=".")

    if code != 0:
        return False, f"Failed to clone repository: {output}"

    return True, "Repository cloned successfully"


async def create_branch(working_dir: str, branch_name: str) -> tuple[bool, str]:
    """Create and checkout a new branch.

    Args:
        working_dir: Path to repository
        branch_name: Name of branch to create

    Returns:
        Tuple of (success, message)
    """
    output, code = await run_git_command(["git", "checkout", "-b", branch_name], cwd=working_dir)

    if code != 0:
        return False, f"Failed to create branch: {output}"

    return True, f"Branch '{branch_name}' created successfully"


async def push_branch(working_dir: str, branch_name: str, access_token: str) -> tuple[bool, str]:
    """Push branch to remote repository.

    Args:
        working_dir: Path to repository
        branch_name: Name of branch to push
        access_token: GitHub access token

    Returns:
        Tuple of (success, message)
    """
    env = {
        "GIT_ASKPASS": "echo",
        "GIT_USERNAME": "x-access-token",
        "GIT_PASSWORD": access_token,
    }

    output, code = await run_git_command(
        ["git", "push", "-u", "origin", branch_name],
        cwd=working_dir,
        env=env,
    )

    if code != 0:
        return False, f"Failed to push branch: {output}"

    return True, f"Branch '{branch_name}' pushed successfully"


async def get_current_branch(working_dir: str) -> tuple[str | None, str]:
    """Get the current branch name.

    Args:
        working_dir: Path to repository

    Returns:
        Tuple of (branch_name, message)
    """
    output, code = await run_git_command(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=working_dir
    )

    if code != 0:
        return None, f"Failed to get current branch: {output}"

    branch = output.strip()
    return branch, "Branch retrieved successfully"


async def commit_changes(working_dir: str, message: str) -> tuple[bool, str]:
    """Commit all changes with a message.

    Args:
        working_dir: Path to repository
        message: Commit message

    Returns:
        Tuple of (success, message)
    """
    # Stage all changes
    output, code = await run_git_command(["git", "add", "-A"], cwd=working_dir)

    if code != 0:
        return False, f"Failed to stage changes: {output}"

    # Commit
    output, code = await run_git_command(["git", "commit", "-m", message], cwd=working_dir)

    if code != 0:
        return False, f"Failed to commit changes: {output}"

    return True, "Changes committed successfully"
