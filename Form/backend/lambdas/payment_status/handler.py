"""
Lambda handler for the paymentStatus endpoint.

Accepts GET with sessionId path parameter, queries TempSessions and
Registrations tables to determine payment status, and returns the
current status to the client for polling.

Environment Variables:
    DYNAMODB_TABLE_TEMP_SESSIONS: DynamoDB table name for temp sessions
    DYNAMODB_TABLE_REGISTRATIONS: DynamoDB table name for registrations
"""

import json
import os
import time

import boto3
from boto3.dynamodb.conditions import Attr


# CORS headers applied to all responses
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
    "Access-Control-Allow-Methods": "GET,OPTIONS",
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


def _find_registration_by_transaction_ref(table, upi_transaction_ref: str) -> dict | None:
    """
    Scan Registrations table for a registration matching the given
    UPI transaction reference.

    Returns the registration item if found, otherwise None.
    """
    try:
        response = table.scan(
            FilterExpression=Attr("upiTransactionRef").eq(upi_transaction_ref)
        )
        items = response.get("Items", [])
        if items:
            return items[0]
        return None
    except Exception as e:
        print(f"ERROR: Failed to scan Registrations table: {e}")
        return None


def lambda_handler(event, context):
    """
    Main Lambda handler for GET /payment-status/{sessionId}.

    Checks the payment status by:
    1. Looking up the session in TempSessions table
    2. If session exists, checking Registrations table for completed payment
       (by upiTransactionRef from the session)
    3. If registration found → "success" with registrationId
    4. If session exists and not expired → "pending"
    5. If session exists but TTL expired → "expired"
    6. If session not found and no registration → "expired"
    """
    # Handle OPTIONS preflight
    if event.get("httpMethod") == "OPTIONS":
        return _build_response(200, {})

    # Extract sessionId from path parameters
    path_parameters = event.get("pathParameters") or {}
    session_id = path_parameters.get("sessionId")

    if not session_id:
        return _build_response(400, {"error": "sessionId path parameter is required"})

    try:
        # Get table references
        temp_sessions_table_name = _get_env("DYNAMODB_TABLE_TEMP_SESSIONS")
        registrations_table_name = _get_env("DYNAMODB_TABLE_REGISTRATIONS")

        dynamodb = _get_dynamodb()
        temp_sessions_table = dynamodb.Table(temp_sessions_table_name)
        registrations_table = dynamodb.Table(registrations_table_name)

        # Step 1: Query TempSessions table for the session
        temp_session_response = temp_sessions_table.get_item(
            Key={"sessionId": session_id}
        )
        temp_session = temp_session_response.get("Item")

        if temp_session:
            # Session exists — check if a registration already exists
            # (payment webhook may have been processed but session not yet deleted)
            upi_transaction_ref = temp_session.get("upiTransactionRef")

            if upi_transaction_ref:
                # Check Registrations table for completed registration
                registration = _find_registration_by_transaction_ref(
                    registrations_table, upi_transaction_ref
                )
                if registration:
                    return _build_response(200, {
                        "status": "success",
                        "registrationId": registration["registrationId"],
                    })

            # No registration found — check TTL expiry
            ttl = temp_session.get("ttl", 0)
            current_time = int(time.time())

            if current_time >= ttl:
                # Session TTL has expired
                return _build_response(200, {"status": "expired"})

            # Session is still active and payment not yet confirmed
            return _build_response(200, {"status": "pending"})

        # Step 2: Session not found in TempSessions
        # The session was either deleted after successful payment processing
        # (webhook deletes the temp session) or expired and cleaned up by TTL.
        # Since we cannot correlate back to a registration without the
        # upiTransactionRef, return "expired" status.
        return _build_response(200, {"status": "expired"})

    except EnvironmentError as e:
        print(f"ERROR: Configuration error: {e}")
        return _build_response(500, {"error": "Internal server configuration error"})
    except Exception as e:
        print(f"ERROR: Failed to check payment status: {e}")
        return _build_response(500, {"error": "Failed to check payment status"})
