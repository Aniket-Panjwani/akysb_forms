"""
Unit tests for the paymentStatus Lambda handler.

Tests cover:
- Successful status check returning "pending" when session exists and not expired
- Successful status check returning "success" when registration found
- Status "expired" when session TTL has passed
- Status "expired" when session not found (deleted by TTL or webhook)
- Missing sessionId path parameter → 400
- DynamoDB errors → 500
- CORS headers on all responses
- OPTIONS preflight handling
"""

import json
import time
from unittest.mock import patch, MagicMock

import pytest

from backend.lambdas.payment_status.handler import lambda_handler, CORS_HEADERS


def make_event(session_id: str | None = None, http_method: str = "GET") -> dict:
    """Build a mock API Gateway event with path parameters."""
    event = {
        "httpMethod": http_method,
        "pathParameters": {"sessionId": session_id} if session_id else None,
    }
    return event


@pytest.fixture
def mock_dynamodb():
    """Patch the DynamoDB resource and provide mock tables."""
    with patch("backend.lambdas.payment_status.handler._get_dynamodb") as mock_get_db:
        mock_resource = MagicMock()
        mock_get_db.return_value = mock_resource

        mock_temp_table = MagicMock()
        mock_reg_table = MagicMock()

        def table_selector(name):
            if name == "BPL-TempSessions":
                return mock_temp_table
            elif name == "BPL-Registrations":
                return mock_reg_table
            return MagicMock()

        mock_resource.Table.side_effect = table_selector

        yield {
            "resource": mock_resource,
            "temp_table": mock_temp_table,
            "reg_table": mock_reg_table,
        }


@pytest.fixture(autouse=True)
def set_env_vars(monkeypatch):
    """Set required environment variables for all tests."""
    monkeypatch.setenv("DYNAMODB_TABLE_TEMP_SESSIONS", "BPL-TempSessions")
    monkeypatch.setenv("DYNAMODB_TABLE_REGISTRATIONS", "BPL-Registrations")


@pytest.fixture(autouse=True)
def reset_dynamodb_singleton():
    """Reset the lazy-initialized DynamoDB singleton between tests."""
    import backend.lambdas.payment_status.handler as handler_module
    handler_module._dynamodb_resource = None
    yield
    handler_module._dynamodb_resource = None


class TestPaymentStatusPending:
    """Tests for pending payment status."""

    def test_returns_pending_when_session_exists_and_not_expired(self, mock_dynamodb):
        future_ttl = int(time.time()) + 1800  # 30 min from now

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": future_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.return_value = {"Items": []}

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "pending"
        assert "registrationId" not in body


class TestPaymentStatusSuccess:
    """Tests for successful payment status."""

    def test_returns_success_with_registration_id_when_registration_found(self, mock_dynamodb):
        future_ttl = int(time.time()) + 1800

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": future_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.return_value = {
            "Items": [
                {
                    "registrationId": "BPL-2025-0001",
                    "upiTransactionRef": "BPL-TXN-abc12345",
                }
            ]
        }

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "success"
        assert body["registrationId"] == "BPL-2025-0001"


class TestPaymentStatusExpired:
    """Tests for expired payment status."""

    def test_returns_expired_when_session_ttl_passed(self, mock_dynamodb):
        past_ttl = int(time.time()) - 60  # expired 1 min ago

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": past_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.return_value = {"Items": []}

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "expired"

    def test_returns_expired_when_session_not_found(self, mock_dynamodb):
        mock_dynamodb["temp_table"].get_item.return_value = {}

        event = make_event("nonexistent-session")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "expired"


class TestPaymentStatusErrors:
    """Tests for error cases."""

    def test_returns_400_when_session_id_missing(self, mock_dynamodb):
        event = {"httpMethod": "GET", "pathParameters": None}
        result = lambda_handler(event, None)

        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "error" in body
        assert "sessionId" in body["error"]

    def test_returns_400_when_session_id_empty(self, mock_dynamodb):
        event = {"httpMethod": "GET", "pathParameters": {"sessionId": ""}}
        result = lambda_handler(event, None)

        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "error" in body

    def test_returns_500_on_dynamodb_error(self, mock_dynamodb):
        mock_dynamodb["temp_table"].get_item.side_effect = Exception("DynamoDB connection error")

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 500
        body = json.loads(result["body"])
        assert "error" in body

    def test_returns_500_on_missing_env_vars(self, monkeypatch):
        monkeypatch.delenv("DYNAMODB_TABLE_TEMP_SESSIONS", raising=False)

        import backend.lambdas.payment_status.handler as handler_module
        handler_module._dynamodb_resource = None

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 500
        body = json.loads(result["body"])
        assert "error" in body


class TestCORSHeaders:
    """Tests for CORS header presence on all response types."""

    def test_success_response_includes_cors_headers(self, mock_dynamodb):
        future_ttl = int(time.time()) + 1800

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": future_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.return_value = {"Items": []}

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        for key, value in CORS_HEADERS.items():
            assert result["headers"][key] == value

    def test_error_response_includes_cors_headers(self, mock_dynamodb):
        event = {"httpMethod": "GET", "pathParameters": None}
        result = lambda_handler(event, None)

        for key, value in CORS_HEADERS.items():
            assert result["headers"][key] == value

    def test_options_preflight_returns_200(self, mock_dynamodb):
        event = {"httpMethod": "OPTIONS", "pathParameters": None}
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        for key, value in CORS_HEADERS.items():
            assert result["headers"][key] == value


class TestRegistrationScanFallback:
    """Tests for edge cases in registration lookup."""

    def test_returns_pending_when_no_transaction_ref_in_session(self, mock_dynamodb):
        """Session exists but has no upiTransactionRef — still pending."""
        future_ttl = int(time.time()) + 1800

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "ttl": future_ttl,
            }
        }

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "pending"

    def test_returns_success_even_when_session_expired_but_registration_exists(self, mock_dynamodb):
        """Session TTL expired but registration was already created."""
        past_ttl = int(time.time()) - 60

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": past_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.return_value = {
            "Items": [
                {
                    "registrationId": "BPL-2025-0042",
                    "upiTransactionRef": "BPL-TXN-abc12345",
                }
            ]
        }

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["status"] == "success"
        assert body["registrationId"] == "BPL-2025-0042"

    def test_handles_registration_scan_failure_gracefully(self, mock_dynamodb):
        """If scan fails, fall through to TTL check (pending or expired)."""
        future_ttl = int(time.time()) + 1800

        mock_dynamodb["temp_table"].get_item.return_value = {
            "Item": {
                "sessionId": "test-session-123",
                "upiTransactionRef": "BPL-TXN-abc12345",
                "ttl": future_ttl,
            }
        }
        mock_dynamodb["reg_table"].scan.side_effect = Exception("Scan failed")

        event = make_event("test-session-123")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        # Falls through since _find_registration returns None on error
        assert body["status"] == "pending"
