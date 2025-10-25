"""Claude Code orchestration service."""

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient


class ClaudeService:
    """Service for orchestrating Claude Code sessions."""

    async def start_session(
        self,
        issue_description: str,
        working_directory: str,
        session_id: str,
    ) -> dict:
        """Start a new Claude Code session for an issue.

        Args:
            issue_description: The issue to work on
            working_directory: Path to the git repository
            session_id: Session ID for tracking

        Returns:
            Dict with conversation history and session metadata
        """
        system_prompt = (
            "You are a software engineering agent assigned to resolve a Linear issue. "
            "You should:\n"
            "1. Understand the issue requirements\n"
            "2. Make necessary code changes\n"
            "3. Test your changes locally if possible\n"
            "4. Commit and push your changes when ready\n\n"
            "After making changes, use git to commit with a meaningful message "
            "and push to the current branch."
        )

        options = ClaudeAgentOptions(
            cwd=working_directory,
            system_prompt=system_prompt,
            allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
            permission_mode="acceptEdits",
        )

        conversation_history = []

        async with ClaudeSDKClient(options=options) as client:
            prompt = f"Please resolve this Linear issue:\n\n{issue_description}"
            await client.query(prompt)

            # Collect all messages from the response
            async for message in client.receive_response():
                conversation_history.append(message)

        return {
            "session_id": session_id,
            "conversation_history": conversation_history,
            "status": "completed",
        }

    async def continue_session(
        self,
        working_directory: str,
        session_id: str,
        new_context: str,
    ) -> dict:
        """Continue a Claude Code session with new context.

        Used when there are CI failures or code review feedback.

        Args:
            working_directory: Path to the git repository
            session_id: Session ID for tracking
            new_context: New context/feedback to address

        Returns:
            Dict with conversation history from continuation
        """
        system_prompt = (
            "You are a software engineering agent continuing to work on a Linear issue. "
            "You have previously made some changes. "
            "Now you need to address the following feedback and make additional changes. "
            "When you're done, commit and push your changes."
        )

        options = ClaudeAgentOptions(
            cwd=working_directory,
            system_prompt=system_prompt,
            allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep"],
            permission_mode="acceptEdits",
        )

        conversation_history = []

        async with ClaudeSDKClient(options=options) as client:
            await client.query(new_context)

            # Collect all messages from the response
            async for message in client.receive_response():
                conversation_history.append(message)

        return {
            "session_id": session_id,
            "conversation_history": conversation_history,
            "status": "completed",
        }
