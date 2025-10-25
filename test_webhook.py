"""Test script to send example webhook payloads to the server."""

import asyncio
import json

import httpx

EXAMPLE_LINEAR_WEBHOOK = {
    "type": "AgentSessionEvent",
    "action": "created",
    "data": {
        "agentSession": {
            "id": "agent_session_123",
            "issue": {
                "id": "issue_456",
                "identifier": "PROJ-1",
                "title": "Add user authentication to API",
                "description": "Implement JWT-based authentication for the REST API endpoints.",
            },
        },
    },
}

EXAMPLE_GITHUB_CHECK_RUN_WEBHOOK = {
    "action": "completed",
    "check_run": {
        "id": 12345,
        "name": "Tests",
        "conclusion": "failure",
        "status": "completed",
        "details_url": "https://github.com/owner/repo/runs/12345",
        "pull_requests": [{"number": 42}],
    },
    "repository": {"full_name": "owner/repo"},
}

EXAMPLE_GITHUB_PR_REVIEW_WEBHOOK = {
    "action": "submitted",
    "review": {
        "id": 67890,
        "state": "changes_requested",
        "body": "Please add error handling for edge cases and add more tests.",
        "user": {"login": "reviewer_name"},
    },
    "pull_request": {
        "number": 42,
        "title": "Add user authentication",
        "html_url": "https://github.com/owner/repo/pull/42",
    },
    "repository": {"full_name": "owner/repo"},
}


async def send_linear_webhook(url: str = "http://localhost:5000"):
    """Send example Linear webhook."""
    async with httpx.AsyncClient() as client:
        print("📤 Sending Linear webhook...")
        try:
            response = await client.post(
                f"{url}/webhooks/linear",
                json=EXAMPLE_LINEAR_WEBHOOK,
                timeout=10.0,
            )
            print(f"✅ Status: {response.status_code}")
            print(f"📦 Response: {json.dumps(response.json(), indent=2)}")
            return response.status_code == 200
        except Exception as e:
            print(f"❌ Error: {e}")
            return False


async def send_github_check_run_webhook(url: str = "http://localhost:5000"):
    """Send example GitHub check run webhook."""
    async with httpx.AsyncClient() as client:
        print("\n📤 Sending GitHub check run webhook...")
        try:
            response = await client.post(
                f"{url}/webhooks/github",
                json=EXAMPLE_GITHUB_CHECK_RUN_WEBHOOK,
                headers={"X-GitHub-Event": "check_run"},
                timeout=10.0,
            )
            print(f"✅ Status: {response.status_code}")
            print(f"📦 Response: {json.dumps(response.json(), indent=2)}")
            return response.status_code == 200
        except Exception as e:
            print(f"❌ Error: {e}")
            return False


async def send_github_pr_review_webhook(url: str = "http://localhost:5000"):
    """Send example GitHub PR review webhook."""
    async with httpx.AsyncClient() as client:
        print("\n📤 Sending GitHub PR review webhook...")
        try:
            response = await client.post(
                f"{url}/webhooks/github",
                json=EXAMPLE_GITHUB_PR_REVIEW_WEBHOOK,
                headers={"X-GitHub-Event": "pull_request_review"},
                timeout=10.0,
            )
            print(f"✅ Status: {response.status_code}")
            print(f"📦 Response: {json.dumps(response.json(), indent=2)}")
            return response.status_code == 200
        except Exception as e:
            print(f"❌ Error: {e}")
            return False


async def main():
    """Run all tests."""
    print("🧪 Testing Linear Agent Webhooks\n")
    print("=" * 50)

    # Test Linear webhook
    linear_ok = await send_linear_webhook()

    # Wait a bit
    await asyncio.sleep(1)

    # Test GitHub webhooks
    github_check_ok = await send_github_check_run_webhook()
    github_review_ok = await send_github_pr_review_webhook()

    print("\n" + "=" * 50)
    print("\n📊 Results:")
    print(f"  Linear webhook: {'✅ PASS' if linear_ok else '❌ FAIL'}")
    print(f"  GitHub check run: {'✅ PASS' if github_check_ok else '❌ FAIL'}")
    print(f"  GitHub PR review: {'✅ PASS' if github_review_ok else '❌ FAIL'}")

    if all([linear_ok, github_check_ok, github_review_ok]):
        print("\n🎉 All tests passed!")
        return 0
    else:
        print("\n⚠️  Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
