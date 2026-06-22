"""
Lambda handler for the validateAndInitiate endpoint.

Accepts POST with full form data + upload file keys, validates all fields,
generates a UPI payment session, stores a temp session in DynamoDB, and
returns the UPI deep link + QR code data for client-side rendering.

Environment Variables:
    DYNAMODB_TABLE_TEMP_SESSIONS: DynamoDB table name for temp sessions
    UPI_MERCHANT_VPA: UPI merchant Virtual Payment Address
    UPI_MERCHANT_NAME: UPI merchant display name
    REGISTRATION_FEE_AMOUNT: Registration fee in INR
"""

import json
import os
import uuid
from datetime import datetime, timezone

import boto3

from backend.shared.config import SESSION_TTL_SECONDS
from backend.shared.constants import UPI_DEEPLINK_TEMPLATE
from backend.shared.validators import sanitize_input, validate_form


# CORS headers applied to all responses
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
    "Content-Type": "application/json",
}

# DynamoDB resource (lazy-initialized for testability)
_dynamodb_resource = None


def _get_dynamodb():
    """Get or initialize the DynamoDB resource (lazy singleton)."""
    global _dynamodb_resource
    if _dynamodb_resource is None:
        _dynamodb_resource = boto3.resource("dynamodb")
    return _dynamodb_resource


def _get_env(name: str) -> str:
    """Get a required environment variable or raise an error."""
    value = os.environ.get(name)
    if not value:
        raise EnvironmentError(f"Missing required environment variable: {name}")
    return value


def _build_response(status_code: int, body: dict) -> dict:
    """Build an API Gateway proxy response with CORS headers."""
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body),
    }


def _sanitize_form_data(form_data: dict) -> dict:
    """Apply sanitize_input to all string text fields in form data."""
    sanitized = {}
    for key, value in form_data.items():
        if isinstance(value, str):
            sanitized[key] = sanitize_input(value)
        else:
            sanitized[key] = value
    return sanitized


def lambda_handler(event, context):
    """
    Main Lambda handler for POST /register.

    Validates form data, creates a temp session with TTL,
    generates UPI deep link and QR code data, and returns
    session details to the client.
    """
    # Handle OPTIONS preflight
    if event.get("httpMethod") == "OPTIONS":
        return _build_response(200, {})

    # Parse request body
    try:
        body = json.loads(event.get("body", "{}"))
    except (json.JSONDecodeError, TypeError):
        return _build_response(400, {"error": "Invalid JSON in request body"})

    # Extract form data and upload keys from the request
    form_data = body.get("formData")
    upload_keys = body.get("uploadKeys")

    if not form_data:
        return _build_response(400, {"error": "formData is required"})

    if not upload_keys:
        return _build_response(400, {"error": "uploadKeys is required"})

    # Validate required upload keys
    required_upload_keys = ["dobProof", "recentPhoto", "addressProof"]
    missing_keys = [k for k in required_upload_keys if not upload_keys.get(k)]
    if missing_keys:
        return _build_response(400, {
            "error": "Missing upload keys",
            "fields": {k: f"{k} upload is required" for k in missing_keys},
        })

    # Run all validators on form data
    is_valid, errors = validate_form(form_data)

    if not is_valid:
        return _build_response(400, {
            "error": "Validation failed",
            "fields": errors,
        })

    # Sanitize all text fields before storing
    sanitized_form_data = _sanitize_form_data(form_data)

    # Generate session ID and transaction reference
    session_id = str(uuid.uuid4())
    short_uuid = str(uuid.uuid4())[:8]
    upi_transaction_ref = f"BPL-TXN-{short_uuid}"

    # Calculate TTL (30 minutes from now)
    now = datetime.now(timezone.utc)
    ttl_timestamp = int(now.timestamp()) + SESSION_TTL_SECONDS
    created_at = now.isoformat()

    # Get UPI merchant config from environment variables
    merchant_vpa = _get_env("UPI_MERCHANT_VPA")
    merchant_name = _get_env("UPI_MERCHANT_NAME")
    fee_amount = _get_env("REGISTRATION_FEE_AMOUNT")

    # Generate UPI deep link URI
    upi_deep_link = UPI_DEEPLINK_TEMPLATE.format(
        vpa=merchant_vpa,
        name=merchant_name,
        amount=fee_amount,
        ref=upi_transaction_ref,
    )

    # QR code data is the raw URI for client-side QR rendering
    qr_code_data = upi_deep_link

    # Store temp session in DynamoDB
    table_name = _get_env("DYNAMODB_TABLE_TEMP_SESSIONS")
    table = _get_dynamodb().Table(table_name)

    session_item = {
        "sessionId": session_id,
        "createdAt": created_at,
        "ttl": ttl_timestamp,
        "upiTransactionRef": upi_transaction_ref,
        "formData": sanitized_form_data,
        "uploadKeys": {
            "dobProof": upload_keys["dobProof"],
            "recentPhoto": upload_keys["recentPhoto"],
            "addressProof": upload_keys["addressProof"],
        },
    }

    try:
        table.put_item(Item=session_item)
    except Exception as e:
        print(f"ERROR: Failed to store temp session: {e}")
        return _build_response(500, {"error": "Failed to create payment session"})

    # Return session info + UPI payment data
    return _build_response(200, {
        "sessionId": session_id,
        "upiDeepLink": upi_deep_link,
        "qrCodeData": qr_code_data,
        "transactionRef": upi_transaction_ref,
    })
