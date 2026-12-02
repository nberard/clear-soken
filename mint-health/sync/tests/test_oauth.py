"""Le jeton ne doit contenir que des scopes Google Health."""
import os
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("GOOGLE_CLIENT_ID", "test-client")

from healthsync import config, google_health, oauth  # noqa: E402


def test_auth_url_does_not_merge_previous_grants(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "test-client")
    q = parse_qs(urlparse(oauth.build_auth_url()).query)
    assert "include_granted_scopes" not in q
    assert all(s.startswith(config.SCOPE_PREFIX) for s in q["scope"][0].split())


def test_foreign_scopes_detected():
    token = {"scope": f"{config.SCOPE_PREFIX}.sleep.readonly https://www.googleapis.com/auth/gmail.readonly"}
    assert oauth.foreign_scopes(token) == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert oauth.foreign_scopes({"scope": f"{config.SCOPE_PREFIX}.sleep.readonly"}) == []
    assert oauth.foreign_scopes(None) == []


def test_disallowed_scope_error_has_hint():
    e = google_health.ApiError(403, '{"error":{"status":"PERMISSION_DENIED","details":[{"reason":"DISALLOWED_OAUTH_SCOPES"}]}}')
    assert "myaccount.google.com/permissions" in str(e)
