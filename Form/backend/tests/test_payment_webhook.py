"""
Unit tests for the paymentWebhook Lambda handler.

Tests cover:
- Webhook signature verification (valid/invalid)
- Payment failure handling
- Payment success flow (registration persistence, S3 moves, email)
- Edge cases (empty body, missing fields, session not found)
"""

import hashlib
import hmac
import json
import os
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

# Set environment variables before importing handler
os.environ["UPI_WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ["DYNAMODB_TABLE_TEMP_SESSIONS"] = "TestTempSessions"
os.environ["DYNAMODB_TABLE_REGISTRATIONS"] = "TestRegistrations"
os.environ["DYNAMODB_TABLE_COUNTERS"] = "TestCounters"
os.environ["S3_DOCUMENTS_BUCKET"] = "test-documents-bucket"
os.environ["SES_FROM_EMAIL"] = "test@example.com"
os.environ["REGISTRATION_FEE_AMOUNT"] = "1500"


from backend.lambdas.payment_webhook.handler import (
    _build_response,
    _get_source_ip,
    lambda_handler,
    verify_webhook_signature,
)


def _compute_signature(payload: str, secret: str) -> str:
    """Compute valid HMAC-SHA256 signature for a payload."""
    return hmac.HMAC(
        key=secret.encode("utf-8"),
        msg=payload.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()


def _make_event(body: dict, signature: str = None, http_method: str = "POST") -> dict:
    """Create a mock API Gateway event."""
    raw_body = json.dumps(body)
    headers = {}
    if signature is not None:
        headers["X-Webhook-Signature"] = signature

    return {
        "httpMethod": http_method,
        "body": raw_body,
        "headers": headers,
        "requestContext": {
            "identity": {"sourceIp": "192.168.1.1"}
        },
    }


def _make_signed_event(body: dict, secret: str = "test-webhook-secret") -> dict:
    """Create a properly signed API Gateway event."""
    raw_body = json.dumps(body)
    signature = _compute_signature(raw_body, secret)
    return {
        "httpMethod": "POST",
        "body": raw_body,
        "headers": {"X-Webhook-Signature": signature},
        "requestContext": {
            "identity": {"sourceIp": "192.168.1.1"}
        },
    }


SAMPLE_TEMP_SESSION = {
    "sessionId": "test-session-123",
    "createdAt": "2025-01-15T10:00:00+00:00",
    "ttl": 9999999999,
    "upiTransactionRef": "BPL-TXN-abc12345",
    "formData": {
        "center": "Center 1",
        "fullName": "Test Player",
        "dateOfBirth": "1985-06-15",
        "age": 39,
        "contactNumber": "9876543210",
        "countryCode": "+91",
        "email": "player@example.com",
        "playingRole": "All-Rounder",
        "battingStyle": "Right-Handed",
        "bowlingStyle": "Right Arm Pace",
        "previousExperience": "5 years club cricket",
        "tShirtSize": "L",
        "tShirtNumber": 7,
        "gradingConsent": True,
        "termsConsent": True,
    },
    "uploadKeys": {
        "dobProof": "temp/test-session-123/dob-proof.png",
        "recentPhoto": "temp/test-session-123/photo.jpg",
        "addressProof": "temp/test-session-123/address-proof.pdf",
    },
}


class TestVerifyWebhookSignature:
    """Tests for the verify_webhook_signature function."""

    def test_valid_signature(self):
        payload = '{"key": "value"}'
        secret = "my-secret"
        signature = _compute_signature(payload, secret)
        assert verify_webhook_signature(payload, signature, secret) is True

    def test_invalid_signature(self):
        payload = '{"key": "value"}'
        secret = "my-secret"
        assert verify_webhook_signature(payload, "wrong-signature", secret) is False

    def test_wrong_secret(self):
        payload = '{"key": "value"}'
        correct_sig = _compute_signature(payload, "correct-secret")
        assert verify_webhook_signature(payload, correct_sig, "wrong-secret") is False

    def test_empty_payload(self):
        assert verify_webhook_signature("", "sig", "secret") is False

    def test_empty_signature(self):
        assert verify_webhook_signature("payload", "", "secret") is False

    def test_empty_secret(self):
        assert verify_webhook_signature("payload", "sig", "") is False

    def test_none_values(self):
        assert verify_webhook_signature(None, "sig", "secret") is False
        assert verify_webhook_signature("payload", None, "secret") is False
        assert verify_webhook_signature("payload", "sig", None) is False

    def test_modified_payload_fails(self):
        payload = '{"key": "value"}'
        secret = "my-secret"
        signature = _compute_signature(payload, secret)
        modified_payload = '{"key": "modified"}'
        assert verify_webhook_signature(modified_payload, signature, secret) is False


class TestBuildResponse:
    """Tests for the _build_response helper."""

    def test_basic_response(self):
        resp = _build_response(200, {"message": "ok"})
        assert resp["statusCode"] == 200
        assert json.loads(resp["body"]) == {"message": "ok"}
        assert "Access-Control-Allow-Origin" in resp["headers"]

    def test_error_response(self):
        resp = _build_response(401, {"error": "Unauthorized"})
        assert resp["statusCode"] == 401
        assert json.loads(resp["body"]) == {"error": "Unauthorized"}


class TestGetSourceIp:
    """Tests for the _get_source_ip helper."""

    def test_extracts_ip(self):
        event = {"requestContext": {"identity": {"sourceIp": "10.0.0.1"}}}
        assert _get_source_ip(event) == "10.0.0.1"

    def test_missing_ip_returns_unknown(self):
        event = {"requestContext": {}}
        assert _get_source_ip(event) == "unknown"

    def test_empty_event(self):
        assert _get_source_ip({}) == "unknown"


class TestLambdaHandlerOptions:
    """Tests for OPTIONS preflight handling."""

    def test_options_returns_200(self):
        event = {"httpMethod": "OPTIONS", "body": None, "headers": {}}
        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 200


class TestLambdaHandlerInvalidSignature:
    """Tests for webhook signature validation failures."""

    def test_empty_body_returns_400(self):
        event = {"httpMethod": "POST", "body": "", "headers": {}}
        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 400

    def test_missing_signature_returns_401(self):
        event = _make_event({"key": "value"}, signature=None)
        # No signature header means signature is None → verify returns False
        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 401

    def test_invalid_signature_returns_401(self):
        event = _make_event(
            {"transactionRef": "ref", "status": "success", "sessionId": "s1"},
            signature="invalid-sig"
        )
        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 401


class TestLambdaHandlerPaymentFailed:
    """Tests for payment failure webhook handling."""

    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_failed_returns_200(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        payload = {
            "transactionRef": "BPL-TXN-abc123",
            "status": "failed",
            "sessionId": "session-123",
        }
        event = _make_signed_event(payload)

        resp = lambda_handler(event, None)

        assert resp["statusCode"] == 200
        body = json.loads(resp["body"])
        assert "acknowledged" in body["message"].lower() or "failure" in body["message"].lower()

    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_failed_updates_session_status(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        payload = {
            "transactionRef": "BPL-TXN-abc123",
            "status": "failed",
            "sessionId": "session-123",
        }
        event = _make_signed_event(payload)

        lambda_handler(event, None)

        # Verify the temp session was updated with the failure status
        mock_table.update_item.assert_called_once()
        call_kwargs = mock_table.update_item.call_args[1]
        assert call_kwargs["Key"] == {"sessionId": "session-123"}
        assert call_kwargs["ExpressionAttributeValues"][":status"] == "failed"


class TestLambdaHandlerPaymentSuccess:
    """Tests for payment success webhook handling."""

    @patch("backend.lambdas.payment_webhook.handler._get_ses_client")
    @patch("backend.lambdas.payment_webhook.handler._get_s3_client")
    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_success_full_flow(
        self, mock_get_dynamodb, mock_get_s3, mock_get_ses
    ):
        # Setup mocks
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        mock_s3 = MagicMock()
        mock_get_s3.return_value = mock_s3

        mock_ses = MagicMock()
        mock_get_ses.return_value = mock_ses

        # Temp session fetch returns our sample session
        mock_table.get_item.return_value = {"Item": SAMPLE_TEMP_SESSION}

        # Counter update returns incremented value
        mock_table.update_item.return_value = {
            "Attributes": {"currentValue": Decimal("1")}
        }

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "test-session-123",
        }
        event = _make_signed_event(payload)

        resp = lambda_handler(event, None)

        assert resp["statusCode"] == 200
        body = json.loads(resp["body"])
        assert "registrationId" in body
        assert body["registrationId"].startswith("BPL-")

    @patch("backend.lambdas.payment_webhook.handler._get_ses_client")
    @patch("backend.lambdas.payment_webhook.handler._get_s3_client")
    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_success_moves_s3_files(
        self, mock_get_dynamodb, mock_get_s3, mock_get_ses
    ):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        mock_s3 = MagicMock()
        mock_get_s3.return_value = mock_s3

        mock_ses = MagicMock()
        mock_get_ses.return_value = mock_ses

        mock_table.get_item.return_value = {"Item": SAMPLE_TEMP_SESSION}
        mock_table.update_item.return_value = {
            "Attributes": {"currentValue": Decimal("5")}
        }

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "test-session-123",
        }
        event = _make_signed_event(payload)

        lambda_handler(event, None)

        # Verify S3 copy_object was called for each document
        assert mock_s3.copy_object.call_count == 3
        # Verify S3 delete_object was called for each document
        assert mock_s3.delete_object.call_count == 3

    @patch("backend.lambdas.payment_webhook.handler._get_ses_client")
    @patch("backend.lambdas.payment_webhook.handler._get_s3_client")
    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_success_sends_email(
        self, mock_get_dynamodb, mock_get_s3, mock_get_ses
    ):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        mock_s3 = MagicMock()
        mock_get_s3.return_value = mock_s3

        mock_ses = MagicMock()
        mock_get_ses.return_value = mock_ses

        mock_table.get_item.return_value = {"Item": SAMPLE_TEMP_SESSION}
        mock_table.update_item.return_value = {
            "Attributes": {"currentValue": Decimal("1")}
        }

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "test-session-123",
        }
        event = _make_signed_event(payload)

        lambda_handler(event, None)

        # Verify SES send_email was called
        mock_ses.send_email.assert_called_once()
        call_kwargs = mock_ses.send_email.call_args[1]
        assert call_kwargs["Destination"]["ToAddresses"] == ["player@example.com"]
        assert call_kwargs["Source"] == "test@example.com"

    @patch("backend.lambdas.payment_webhook.handler._get_ses_client")
    @patch("backend.lambdas.payment_webhook.handler._get_s3_client")
    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_payment_success_deletes_temp_session(
        self, mock_get_dynamodb, mock_get_s3, mock_get_ses
    ):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        mock_s3 = MagicMock()
        mock_get_s3.return_value = mock_s3

        mock_ses = MagicMock()
        mock_get_ses.return_value = mock_ses

        mock_table.get_item.return_value = {"Item": SAMPLE_TEMP_SESSION}
        mock_table.update_item.return_value = {
            "Attributes": {"currentValue": Decimal("1")}
        }

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "test-session-123",
        }
        event = _make_signed_event(payload)

        lambda_handler(event, None)

        # Verify delete_item was called on the temp sessions table
        mock_table.delete_item.assert_called_with(Key={"sessionId": "test-session-123"})

    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_session_not_found_returns_404(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        # Temp session not found
        mock_table.get_item.return_value = {}

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "nonexistent-session",
        }
        event = _make_signed_event(payload)

        resp = lambda_handler(event, None)

        assert resp["statusCode"] == 404

    def test_missing_required_fields_returns_400(self):
        # Missing sessionId
        payload = {
            "transactionRef": "BPL-TXN-abc123",
            "status": "success",
        }
        event = _make_signed_event(payload)

        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 400

    def test_invalid_json_with_valid_signature_returns_400(self):
        # Valid signature but body is not valid JSON
        raw_body = "not-json-{{"
        signature = _compute_signature(raw_body, "test-webhook-secret")
        event = {
            "httpMethod": "POST",
            "body": raw_body,
            "headers": {"X-Webhook-Signature": signature},
            "requestContext": {"identity": {"sourceIp": "10.0.0.1"}},
        }

        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 400


class TestRegistrationIdFormat:
    """Tests for registration ID generation format."""

    @patch("backend.lambdas.payment_webhook.handler._get_ses_client")
    @patch("backend.lambdas.payment_webhook.handler._get_s3_client")
    @patch("backend.lambdas.payment_webhook.handler._get_dynamodb")
    def test_registration_id_format_zero_padded(
        self, mock_get_dynamodb, mock_get_s3, mock_get_ses
    ):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb

        mock_s3 = MagicMock()
        mock_get_s3.return_value = mock_s3

        mock_ses = MagicMock()
        mock_get_ses.return_value = mock_ses

        mock_table.get_item.return_value = {"Item": SAMPLE_TEMP_SESSION}
        # Counter returns value 42 — should be zero-padded to 0042
        mock_table.update_item.return_value = {
            "Attributes": {"currentValue": Decimal("42")}
        }

        payload = {
            "transactionRef": "BPL-TXN-abc12345",
            "status": "success",
            "sessionId": "test-session-123",
        }
        event = _make_signed_event(payload)

        resp = lambda_handler(event, None)

        body = json.loads(resp["body"])
        reg_id = body["registrationId"]
        # Format: BPL-YYYY-NNNN
        parts = reg_id.split("-")
        assert parts[0] == "BPL"
        assert len(parts[1]) == 4  # Year
        assert parts[1].isdigit()
        assert len(parts[2]) == 4  # Zero-padded number
        assert parts[2] == "0042"
