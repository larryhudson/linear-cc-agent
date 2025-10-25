"""Session management for agent sessions with in-memory storage."""

import uuid
from datetime import datetime

from app.models import AgentSession, SessionStatus


class SessionManager:
    """Manages agent sessions in memory (MVP - no database)."""

    def __init__(self):
        """Initialize the session manager."""
        self.sessions: dict[str, AgentSession] = {}

    def create_session(
        self,
        linear_issue_id: str,
        linear_agent_session_id: str,
        github_repo: str,
        github_branch: str,
        working_directory: str,
    ) -> AgentSession:
        """Create a new session."""
        session = AgentSession(
            id=str(uuid.uuid4()),
            linear_issue_id=linear_issue_id,
            linear_agent_session_id=linear_agent_session_id,
            github_repo=github_repo,
            github_branch=github_branch,
            working_directory=working_directory,
        )
        self.sessions[session.id] = session
        return session

    def get_session(self, session_id: str) -> AgentSession | None:
        """Get a session by ID."""
        return self.sessions.get(session_id)

    def get_session_by_linear_issue(self, issue_id: str) -> AgentSession | None:
        """Get a session by Linear issue ID."""
        for session in self.sessions.values():
            if session.linear_issue_id == issue_id:
                return session
        return None

    def get_session_by_pr_number(self, repo: str, pr_number: int) -> AgentSession | None:
        """Get a session by GitHub repo and PR number."""
        for session in self.sessions.values():
            if session.github_repo == repo and session.github_pr_number == pr_number:
                return session
        return None

    def update_session_status(self, session_id: str, status: SessionStatus) -> AgentSession | None:
        """Update session status."""
        session = self.get_session(session_id)
        if session:
            session.status = status
            session.updated_at = datetime.utcnow()
        return session

    def update_session_pr(self, session_id: str, pr_number: int) -> AgentSession | None:
        """Update session with GitHub PR number."""
        session = self.get_session(session_id)
        if session:
            session.github_pr_number = pr_number
            session.updated_at = datetime.utcnow()
        return session

    def add_conversation_message(self, session_id: str, message: dict) -> AgentSession | None:
        """Add a message to session conversation history."""
        session = self.get_session(session_id)
        if session:
            session.conversation_history.append(message)
            session.updated_at = datetime.utcnow()
        return session

    def list_sessions(self) -> list[AgentSession]:
        """Get all sessions."""
        return list(self.sessions.values())


# Global session manager instance
_session_manager: SessionManager | None = None


def get_session_manager() -> SessionManager:
    """Get the global session manager instance."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager
