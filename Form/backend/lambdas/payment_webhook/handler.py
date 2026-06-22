"""
Lambda handler for the paymentWebhook endpoint.

Accepts POST from the UPI Payment Service with payment result payload and
signature header. Verifies the webhook signature using HMAC-SHA256, and on
payment success persists the registration, moves documents, and sends a
confirmation email via SES.

Environment Variables:
    UPI_WEBHOOK_SECRET: Shared secret for HMAC-SHA256 signature verification
    DYNAMODB_TABLE_TEMP_SESSIONS: DynamoDB table for temporary sessions
    DYNAMODB_TABLE_REGISTRATIONS: DynamoDB table for permanent registrations
    DYNAMODB_TABLE_COUNTERS: DynamoDB table for atomic counters
    S3_DOCUMENTS_BUCKET: S3 bucket for uploaded documents
    SES_FROM_EMAIL: Verified SES sender email address
    REGISTRATION_FEE_AMOUNT: Registration fee in INR
"""

import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# CORS headers applied to all responses
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token,X-Webhook-Signature",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
    "Content-Type": "application/json",
}

# AWS clients (lazy-initialized for testability)
_dynamodb_resource = None
_s3_client = None
_ses_client = None


def _get_dynamodb():
    """Get or initialize the DynamoDB resource."""
    global _dynamodb_resource
    if _dynamodb_resource is None:
        _dynamodb_resource = boto3.resource("dynamodb")
    return _dynamodb_resource


def _get_s3_client():
    """Get or initialize the S3 client."""
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client("s3")
    return _s3_client


def _get_ses_client():
    """Get or initialize the SES client."""
    global _ses_client
    if _ses_client is None:
        _ses_client = boto3.client("ses")
    return _ses_client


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


def verify_webhook_signature(payload: str, signature: str, secret: str) -> bool:
    """
    Verify the HMAC-SHA256 webhook signature.

    Args:
        payload: The raw request body string.
        signature: The signature from the X-Webhook-Signature header.
        secret: The shared webhook secret.

    Returns:
        True if the signature is valid, False otherwise.
    """
    if not payload or not signature or not secret:
        return False

    expected = hmac.HMAC(
        key=secret.encode("utf-8"),
        msg=payload.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected, signature)


def _generate_registration_id() -> str:
    """
    Generate a sequential registration ID using an atomic counter.

    Format: BPL-{YEAR}-{NNNN} (zero-padded to 4 digits).
    Uses DynamoDB atomic counter from Counters table.
    """
    table_name = _get_env("DYNAMODB_TABLE_COUNTERS")
    table = _get_dynamodb().Table(table_name)

    current_year = datetime.now(timezone.utc).year

    # Atomic increment of the counter
    response = table.update_item(
        Key={"counterName": "registrationId"},
        UpdateExpression="SET currentValue = if_not_exists(currentValue, :start) + :inc",
        ExpressionAttributeValues={
            ":start": 0,
            ":inc": 1,
        },
        ReturnValues="UPDATED_NEW",
    )

    counter_value = int(response["Attributes"]["currentValue"])
    return f"BPL-{current_year}-{counter_value:04d}"


def _move_s3_files(session_id: str, registration_id: str, upload_keys: dict) -> dict:
    """
    Move uploaded files from temp/ prefix to registrations/ prefix in S3.

    Args:
        session_id: The temp session ID (source prefix).
        registration_id: The registration ID (destination prefix).
        upload_keys: Dict mapping document type to S3 key.

    Returns:
        Dict mapping document type to new S3 key. Keys with move failures
        retain their original temp/ path.
    """
    bucket = _get_env("S3_DOCUMENTS_BUCKET")
    s3 = _get_s3_client()
    new_keys = {}

    for doc_type, source_key in upload_keys.items():
        # Derive filename from the source key
        filename = source_key.split("/")[-1] if "/" in source_key else source_key
        dest_key = f"registrations/{registration_id}/{filename}"

        try:
            # Copy to new location
            s3.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": source_key},
                Key=dest_key,
            )
            # Delete the original
            s3.delete_object(Bucket=bucket, Key=source_key)
            new_keys[doc_type] = dest_key
        except ClientError as e:
            logger.error(
                f"Failed to move S3 file {source_key} -> {dest_key}: {e}"
            )
            # Keep original key on failure
            new_keys[doc_type] = source_key

    return new_keys


def _send_confirmation_email(
    recipient_email: str,
    registration_id: str,
    center: str,
    amount: int,
    timestamp: str,
) -> bool:
    """
    Send registration confirmation email via AWS SES.

    Args:
        recipient_email: Player's email address.
        registration_id: The generated registration ID.
        center: The selected center name.
        amount: Payment amount in INR.
        timestamp: Registration timestamp (ISO-8601).

    Returns:
        True if email sent successfully, False otherwise.
    """
    from_email = _get_env("SES_FROM_EMAIL")
    ses = _get_ses_client()

    subject = f"Box Premier League Registration Confirmed - {registration_id}"
    body_text = (
        f"Dear Player,\n\n"
        f"Your registration for the Box Premier League has been confirmed.\n\n"
        f"Registration Details:\n"
        f"  Registration ID: {registration_id}\n"
        f"  Center: {center}\n"
        f"  Amount Paid: ₹{amount}\n"
        f"  Registration Time: {timestamp}\n\n"
        f"Please keep this email for your records.\n\n"
        f"Thank you,\n"
        f"Box Premier League Team"
    )

    try:
        ses.send_email(
            Source=from_email,
            Destination={"ToAddresses": [recipient_email]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text, "Charset": "UTF-8"},
                },
            },
        )
        return True
    except ClientError as e:
        logger.error(f"SES send_email failed for {recipient_email}: {e}")
        return False


def _get_source_ip(event: dict) -> str:
    """Extract the source IP address from the API Gateway event."""
    request_context = event.get("requestContext", {})
    identity = request_context.get("identity", {})
    return identity.get("sourceIp", "unknown")


def lambda_handler(event, context):
    """
    Main Lambda handler for POST /payment-webhook.

    Processes payment webhooks from the UPI Payment Service:
    1. Verifies the HMAC-SHA256 signature
    2. On payment failure: acknowledges receipt
    3. On payment success: persists registration, moves files, sends email
    """
    # Handle OPTIONS preflight
    if event.get("httpMethod") == "OPTIONS":
        return _build_response(200, {})

    # Get raw body for signature verification
    raw_body = event.get("body", "")
    if not raw_body:
        return _build_response(400, {"error": "Empty request body"})

    # Extract signature from headers (case-insensitive header lookup)
    headers = event.get("headers", {}) or {}
    signature = None
    for key, value in headers.items():
        if key.lower() == "x-webhook-signature":
            signature = value
            break

    # Verify webhook signature
    webhook_secret = _get_env("UPI_WEBHOOK_SECRET")

    if not verify_webhook_signature(raw_body, signature, webhook_secret):
        # Log the failed verification attempt
        source_ip = _get_source_ip(event)
        payload_hash = hashlib.sha256(raw_body.encode("utf-8")).hexdigest()
        timestamp = datetime.now(timezone.utc).isoformat()

        logger.warning(
            f"Invalid webhook signature - IP: {source_ip}, "
            f"Timestamp: {timestamp}, Payload Hash: {payload_hash}"
        )

        return _build_response(401, {"error": "Invalid webhook signature"})

    # Parse the verified payload
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, TypeError):
        return _build_response(400, {"error": "Invalid JSON payload"})

    # Extract payment result fields
    transaction_ref = payload.get("transactionRef")
    payment_status = payload.get("status")
    session_id = payload.get("sessionId")

    if not transaction_ref or not payment_status or not session_id:
        return _build_response(400, {"error": "Missing required fields in payload"})

    # Handle payment failure — acknowledge receipt
    if payment_status != "success":
        logger.info(
            f"Payment failed for session {session_id}, "
            f"status: {payment_status}, ref: {transaction_ref}"
        )
        # Optionally update temp session with failure status
        try:
            table_name = _get_env("DYNAMODB_TABLE_TEMP_SESSIONS")
            table = _get_dynamodb().Table(table_name)
            table.update_item(
                Key={"sessionId": session_id},
                UpdateExpression="SET paymentStatus = :status",
                ExpressionAttributeValues={":status": payment_status},
            )
        except ClientError as e:
            logger.error(f"Failed to update temp session status: {e}")

        return _build_response(200, {"message": "Payment failure acknowledged"})

    # --- Payment Success Flow ---

    # 1. Fetch temp session from DynamoDB
    temp_table_name = _get_env("DYNAMODB_TABLE_TEMP_SESSIONS")
    temp_table = _get_dynamodb().Table(temp_table_name)

    try:
        response = temp_table.get_item(Key={"sessionId": session_id})
    except ClientError as e:
        logger.error(f"Failed to fetch temp session {session_id}: {e}")
        return _build_response(500, {"error": "Internal server error"})

    session_item = response.get("Item")
    if not session_item:
        logger.warning(f"Temp session not found: {session_id}")
        return _build_response(404, {"error": "Session not found"})

    form_data = session_item.get("formData", {})
    upload_keys = session_item.get("uploadKeys", {})

    # 2. Generate sequential registration ID
    try:
        registration_id = _generate_registration_id()
    except Exception as e:
        logger.error(f"Failed to generate registration ID: {e}")
        return _build_response(500, {"error": "Failed to generate registration ID"})

    # 3. Move uploaded files from temp/ to registrations/ in S3
    docs_move_success = True
    new_document_keys = _move_s3_files(session_id, registration_id, upload_keys)

    # Check if any files failed to move (still have temp/ prefix)
    for doc_type, key in new_document_keys.items():
        if key.startswith("temp/"):
            docs_move_success = False
            break

    # 4. Write permanent registration record
    registration_timestamp = datetime.now(timezone.utc).isoformat()
    fee_amount = int(_get_env("REGISTRATION_FEE_AMOUNT"))

    registration_item = {
        "registrationId": registration_id,
        "center": form_data.get("center", ""),
        "fullName": form_data.get("fullName", ""),
        "dateOfBirth": form_data.get("dateOfBirth", ""),
        "age": form_data.get("age", 0),
        "contactNumber": form_data.get("contactNumber", ""),
        "countryCode": form_data.get("countryCode", ""),
        "email": form_data.get("email", ""),
        "playingRole": form_data.get("playingRole", ""),
        "battingStyle": form_data.get("battingStyle", ""),
        "bowlingStyle": form_data.get("bowlingStyle", ""),
        "previousExperience": form_data.get("previousExperience", ""),
        "tShirtSize": form_data.get("tShirtSize", ""),
        "tShirtNumber": form_data.get("tShirtNumber", 0),
        "gradingConsent": form_data.get("gradingConsent", False),
        "termsConsent": form_data.get("termsConsent", False),
        "upiTransactionRef": transaction_ref,
        "paymentAmount": fee_amount,
        "paymentStatus": "success",
        "registrationTimestamp": registration_timestamp,
        "documents": new_document_keys,
        "exportStatus": "exportPending",
        "emailStatus": "pending",
        "emailRetryCount": 0,
        "documentsMoveStatus": "success" if docs_move_success else "failed",
    }

    reg_table_name = _get_env("DYNAMODB_TABLE_REGISTRATIONS")
    reg_table = _get_dynamodb().Table(reg_table_name)

    try:
        reg_table.put_item(Item=registration_item)
    except ClientError as e:
        logger.error(f"Failed to write registration {registration_id}: {e}")
        return _build_response(500, {"error": "Failed to persist registration"})

    # 5. Delete temp session record
    try:
        temp_table.delete_item(Key={"sessionId": session_id})
    except ClientError as e:
        # Non-fatal: TTL will clean it up eventually
        logger.warning(f"Failed to delete temp session {session_id}: {e}")

    # 6. Send confirmation email via SES
    email_sent = _send_confirmation_email(
        recipient_email=form_data.get("email", ""),
        registration_id=registration_id,
        center=form_data.get("center", ""),
        amount=fee_amount,
        timestamp=registration_timestamp,
    )

    # Update email status in registration record
    email_status = "sent" if email_sent else "failed"
    try:
        reg_table.update_item(
            Key={"registrationId": registration_id},
            UpdateExpression="SET emailStatus = :status",
            ExpressionAttributeValues={":status": email_status},
        )
    except ClientError as e:
        logger.warning(f"Failed to update email status for {registration_id}: {e}")

    # 7. Return success
    return _build_response(200, {
        "message": "Payment processed successfully",
        "registrationId": registration_id,
    })
