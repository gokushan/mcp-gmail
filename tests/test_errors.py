"""Error classification for tool wrappers."""

from __future__ import annotations

from unittest.mock import Mock

import pytest
from googleapiclient.errors import HttpError

from glpi_mcp_gmail.infrastructure.gmail.oauth import (
    OAuthError,
    OAuthNotInitializedError,
)
from glpi_mcp_gmail.tools.errors import classify


def _http_error(status: int, reason: str = "error") -> HttpError:
    resp = Mock()
    resp.status = status
    resp.reason = reason
    return HttpError(resp=resp, content=b"{}")


class TestClassify:
    def test_oauth_not_initialized(self):
        out = classify(OAuthNotInitializedError("no token"))
        assert out["code"] == "oauth_not_initialized"
        assert "no token" in out["message"]

    def test_generic_oauth_error_is_not_downgraded_to_not_initialized(self):
        """Both inherit from OAuthError — the more specific subtype must win."""
        out = classify(OAuthError("refresh failed"))
        assert out["code"] == "oauth_error"

    def test_http_401_classified_as_auth(self):
        out = classify(_http_error(401))
        assert out["code"] == "gmail_auth_error"

    def test_http_403_classified_as_auth(self):
        out = classify(_http_error(403))
        assert out["code"] == "gmail_auth_error"

    @pytest.mark.parametrize("status", [400, 404, 500, 503])
    def test_http_other_status_is_generic_api_error(self, status: int):
        out = classify(_http_error(status))
        assert out["code"] == "gmail_api_error"

    def test_unknown_exception_falls_back_to_internal_error(self):
        out = classify(ValueError("boom"))
        assert out["code"] == "internal_error"
        assert "ValueError" in out["message"]
