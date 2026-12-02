"""Smoke tests that representative private API routes reject anonymous requests."""
import pytest


@pytest.mark.parametrize(
    "path",
    [
        "/me/profile",
        "/me/settings",
        "/me/notifications",
        "/me/notifications/unread",
        "/me/hidden",
        "/me/group-invites",
        "/me/group-inbox",
        "/groups",
        "/plans",
        "/posts",
        "/chat/inbox",
        "/users/someone/public",
    ],
)
def test_private_get_routes_reject_requests_without_bearer_token(client, path):
    response = client.get(path)
    assert response.status_code == 401, (path, response.status_code, response.text)
    assert response.headers.get("www-authenticate") == "Bearer"
