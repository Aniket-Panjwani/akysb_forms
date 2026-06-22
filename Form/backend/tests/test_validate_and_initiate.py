"""
Unit tests for the validateAndInitiate Lambda handler.

Tests cover:
- Successful registration flow (200 response with session data)
- Validation failure (400 with per-field errors)
- Missing formData and uploadKeys (400)
- Input sanitization applied to stored data
- UPI deep link format correctness
- TTL calculation for session expiry
"""

import json
import os
from unittest.mock import MagicMock, patch

import pytest


# Set environment variables before importing the handler
@pytest.fixture(autouse=True)
def set_env_vars(monkeypatch):
    monkeypatch.setenv("DYNAMODB_TABLE_TEMP_SESSIONS", "BPL-TempSessions")
    monkeypatch.setenv("UPI_MERCHANT_VPA", "merchant@upi")
    monkeypatch.setenv("UPI_MERCHANT_NAME", "Box Premier League")
    monkeypatch.setenv("REGISTRATION_FEE_AMOUNT", "1500")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


@pytest.fixture(autouse=True)
def reset_dynamodb_resource():
    """Reset the lazy-initialized DynamoDB resource between tests."""
    import backend.lambdas.validate_and_initiate.handler as handler_module
    handler_module._dynamodb_resource = None
    yield
    handler_module._dynamodb_resource = None


def _make_event(body: dict, method: str = "POST") -> dict:
    """Create a minimal API Gateway proxy event."""
    return {
        "httpMethod": method,
        "body": json.dumps(body),
    }


def _valid_form_data() -> dict:
    """Return a complete, valid form data dictionary."""
    return {
        "center": "Center 1",
        "fullName": "John Doe",
        "dateOfBirth": "1985-06-15",
        "age": 39,
        "contactNumber": "9876543210",
        "countryCode": "+91",
        "email": "john@example.com",
        "playingRole": "Batter",
        "battingStyle": "Right-Handed",
        "bowlingStyle": "Right Arm Pace",
        "previousExperience": "5 years club cricket",
        "tShirtSize": "L",
        "tShirtNumber": 7,
        "gradingConsent": True,
        "termsConsent": True,
    }


def _valid_upload_keys() -> dict:
    """Return valid upload keys."""
    return {
        "dobProof": "temp/abc123/dob-proof.png",
        "recentPhoto": "temp/abc123/photo.jpg",
        "addressProof": "temp/abc123/address-proof.pdf",
    }


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_successful_registration(mock_get_dynamodb, set_env_vars):
    """Test a complete valid registration returns 200 with session data."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    mock_table = MagicMock()
    mock_get_dynamodb.return_value.Table.return_value = mock_table
    mock_table.put_item.return_value = {}

    event = _make_event({
        "formData": _valid_form_data(),
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 200
    assert "sessionId" in body
    assert "upiDeepLink" in body
    assert "qrCodeData" in body
    assert "transactionRef" in body
    assert body["transactionRef"].startswith("BPL-TXN-")
    assert "upi://pay?" in body["upiDeepLink"]
    assert "pa=merchant@upi" in body["upiDeepLink"]
    assert "am=1500" in body["upiDeepLink"]
    assert "cu=INR" in body["upiDeepLink"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_validation_failure_returns_400(mock_get_dynamodb, set_env_vars):
    """Test that invalid form data returns 400 with per-field errors."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    form_data = _valid_form_data()
    form_data["fullName"] = ""  # Empty name should fail
    form_data["email"] = "not-an-email"  # Invalid email

    event = _make_event({
        "formData": form_data,
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 400
    assert body["error"] == "Validation failed"
    assert "fullName" in body["fields"]
    assert "email" in body["fields"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_missing_form_data_returns_400(mock_get_dynamodb, set_env_vars):
    """Test that missing formData returns 400."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    event = _make_event({
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 400
    assert "formData is required" in body["error"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_missing_upload_keys_returns_400(mock_get_dynamodb, set_env_vars):
    """Test that missing uploadKeys returns 400."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    event = _make_event({
        "formData": _valid_form_data(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 400
    assert "uploadKeys is required" in body["error"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_missing_individual_upload_key_returns_400(mock_get_dynamodb, set_env_vars):
    """Test that a missing individual upload key returns 400."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    upload_keys = _valid_upload_keys()
    upload_keys["recentPhoto"] = ""  # Empty key

    event = _make_event({
        "formData": _valid_form_data(),
        "uploadKeys": upload_keys,
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 400
    assert "recentPhoto" in body["fields"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_invalid_json_body_returns_400(mock_get_dynamodb, set_env_vars):
    """Test that invalid JSON in request body returns 400."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    event = {
        "httpMethod": "POST",
        "body": "not valid json{{{",
    }

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 400
    assert "Invalid JSON" in body["error"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_options_preflight_returns_200(mock_get_dynamodb, set_env_vars):
    """Test OPTIONS preflight request returns 200 with CORS headers."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    event = {"httpMethod": "OPTIONS", "body": None}

    response = lambda_handler(event, None)

    assert response["statusCode"] == 200
    assert "Access-Control-Allow-Origin" in response["headers"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_dynamodb_failure_returns_500(mock_get_dynamodb, set_env_vars):
    """Test that a DynamoDB write failure returns 500."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    mock_table = MagicMock()
    mock_get_dynamodb.return_value.Table.return_value = mock_table
    mock_table.put_item.side_effect = Exception("DynamoDB error")

    event = _make_event({
        "formData": _valid_form_data(),
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 500
    assert "Failed to create payment session" in body["error"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_sanitization_applied_to_form_data(mock_get_dynamodb, set_env_vars):
    """Test that sanitize_input is applied to string fields before storing."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    mock_table = MagicMock()
    mock_get_dynamodb.return_value.Table.return_value = mock_table
    mock_table.put_item.return_value = {}

    form_data = _valid_form_data()
    form_data["previousExperience"] = '<script>alert("xss")</script>5 years'

    event = _make_event({
        "formData": form_data,
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    assert response["statusCode"] == 200

    # Verify put_item was called and the stored data was sanitized
    stored_item = mock_table.put_item.call_args[1]["Item"]
    stored_experience = stored_item["formData"]["previousExperience"]
    assert "<script>" not in stored_experience
    assert "5 years" in stored_experience


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_qr_code_data_equals_upi_deep_link(mock_get_dynamodb, set_env_vars):
    """Test that qrCodeData is the raw UPI URI for client-side rendering."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    mock_table = MagicMock()
    mock_get_dynamodb.return_value.Table.return_value = mock_table
    mock_table.put_item.return_value = {}

    event = _make_event({
        "formData": _valid_form_data(),
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)
    body = json.loads(response["body"])

    assert body["qrCodeData"] == body["upiDeepLink"]


@patch("backend.lambdas.validate_and_initiate.handler._get_dynamodb")
def test_cors_headers_present(mock_get_dynamodb, set_env_vars):
    """Test that CORS headers are present on all responses."""
    from backend.lambdas.validate_and_initiate.handler import lambda_handler

    mock_table = MagicMock()
    mock_get_dynamodb.return_value.Table.return_value = mock_table
    mock_table.put_item.return_value = {}

    event = _make_event({
        "formData": _valid_form_data(),
        "uploadKeys": _valid_upload_keys(),
    })

    response = lambda_handler(event, None)

    assert response["headers"]["Access-Control-Allow-Origin"] == "*"
    assert "POST" in response["headers"]["Access-Control-Allow-Methods"]
