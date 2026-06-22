"""
Lambda handler for the exportToSheets function (DynamoDB Stream trigger).

Triggered by DynamoDB Streams on the Registrations table for INSERT events.
Parses the stream record to extract registration data, authenticates with
Google Sheets API using service account credentials, and appends a row with
exactly 16 columns.

Retries up to 3 times with 2-second delay on Sheets API failure. If all
retries fail, updates the registration's exportStatus to 'exportPending'
in DynamoDB.

Environment Variables:
    GOOGLE_SHEETS_SPREADSHEET_ID: The target Google Sheets spreadsheet ID
    GOOGLE_SHEETS_CREDENTIALS: JSON string of Google service account credentials
                               (alternatively stored in Secrets Manager)
    DYNAMODB_TABLE_REGISTRATIONS: DynamoDB table for permanent registrations
"""

import json
import logging
import os
import time
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 2

# AWS clients (lazy-initialized for testability)
_dynamodb_resource = None
_secrets_client = None


def _get_dynamodb():
    """Get or initialize the DynamoDB resource."""
    global _dynamodb_resource
    if _dynamodb_resource is None:
        _dynamodb_resource = boto3.resource("dynamodb")
    return _dynamodb_resource


def _get_secrets_client():
    """Get or initialize the Secrets Manager client."""
    global _secrets_client
    if _secrets_client is None:
        _secrets_client = boto3.client("secretsmanager")
    return _secrets_client


def _get_env(name: str) -> str:
    """Get a required environment variable or raise an error."""
    value = os.environ.get(name)
    if not value:
        raise EnvironmentError(f"Missing required environment variable: {name}")
    return value


def _get_google_credentials():
    """
    Retrieve Google service account credentials.

    Checks GOOGLE_SHEETS_CREDENTIALS env var first (JSON string).
    Falls back to Secrets Manager if GOOGLE_SHEETS_SECRET_NAME is set.

    Returns:
        google.oauth2.service_account.Credentials object.
    """
    from google.oauth2 import service_account

    # Try environment variable first
    creds_json = os.environ.get("GOOGLE_SHEETS_CREDENTIALS")

    if not creds_json:
        # Fall back to Secrets Manager
        secret_name = os.environ.get("GOOGLE_SHEETS_SECRET_NAME")
        if not secret_name:
            raise EnvironmentError(
                "Neither GOOGLE_SHEETS_CREDENTIALS nor GOOGLE_SHEETS_SECRET_NAME "
                "environment variable is set"
            )
        secrets_client = _get_secrets_client()
        try:
            response = secrets_client.get_secret_value(SecretId=secret_name)
            creds_json = response["SecretString"]
        except ClientError as e:
            logger.error(f"Failed to retrieve secret {secret_name}: {e}")
            raise

    creds_info = json.loads(creds_json)
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    credentials = service_account.Credentials.from_service_account_info(
        creds_info, scopes=scopes
    )
    return credentials


def _build_sheets_service(credentials):
    """
    Build the Google Sheets API service client.

    Args:
        credentials: Google service account credentials.

    Returns:
        Google Sheets API service resource.
    """
    from googleapiclient.discovery import build

    service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
    return service


def _parse_dynamodb_stream_value(value):
    """
    Parse a DynamoDB Stream record attribute value to a Python value.

    DynamoDB Stream records use typed attribute maps like:
    {"S": "string"}, {"N": "123"}, {"BOOL": true}, {"M": {...}}, {"L": [...]}

    Args:
        value: A DynamoDB typed attribute value dict.

    Returns:
        The parsed Python value.
    """
    if "S" in value:
        return value["S"]
    elif "N" in value:
        # Return as int if it's a whole number, otherwise as Decimal
        num_str = value["N"]
        if "." in num_str:
            return float(num_str)
        return int(num_str)
    elif "BOOL" in value:
        return value["BOOL"]
    elif "NULL" in value:
        return None
    elif "M" in value:
        return {k: _parse_dynamodb_stream_value(v) for k, v in value["M"].items()}
    elif "L" in value:
        return [_parse_dynamodb_stream_value(item) for item in value["L"]]
    else:
        # Fallback: return the raw value
        return str(value)


def _parse_stream_record(record: dict) -> dict:
    """
    Parse a DynamoDB Stream INSERT record into a flat registration dict.

    Args:
        record: The DynamoDB Stream record (NewImage from the event).

    Returns:
        Dict with registration field values.
    """
    parsed = {}
    for key, value in record.items():
        parsed[key] = _parse_dynamodb_stream_value(value)
    return parsed


def _registration_to_export_row(registration: dict) -> list:
    """
    Convert a parsed registration dict to a 16-column export row.

    Column order: registration ID, center, full name, date of birth, age,
    contact number, email address, playing role, batting style, bowling style,
    previous cricket experience, t-shirt size, t-shirt number,
    UPI transaction reference, payment amount, registration timestamp.

    Args:
        registration: Parsed registration data dict.

    Returns:
        List of 16 values in the specified column order.
    """
    return [
        str(registration.get("registrationId", "")),
        str(registration.get("center", "")),
        str(registration.get("fullName", "")),
        str(registration.get("dateOfBirth", "")),
        registration.get("age", 0),
        str(registration.get("contactNumber", "")),
        str(registration.get("email", "")),
        str(registration.get("playingRole", "")),
        str(registration.get("battingStyle", "")),
        str(registration.get("bowlingStyle", "")),
        str(registration.get("previousExperience", "")),
        str(registration.get("tShirtSize", "")),
        registration.get("tShirtNumber", 0),
        str(registration.get("upiTransactionRef", "")),
        registration.get("paymentAmount", 0),
        str(registration.get("registrationTimestamp", "")),
    ]


def _append_to_sheets(service, spreadsheet_id: str, row: list) -> bool:
    """
    Append a row to the Google Sheets spreadsheet.

    Args:
        service: Google Sheets API service resource.
        spreadsheet_id: The target spreadsheet ID.
        row: List of 16 column values to append.

    Returns:
        True if append was successful, False otherwise.
    """
    try:
        body = {"values": [row]}
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range="Sheet1!A:P",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body=body,
        ).execute()
        return True
    except Exception as e:
        logger.error(f"Google Sheets API append failed: {e}")
        return False


def _update_export_status(registration_id: str, status: str):
    """
    Update the exportStatus field of a registration in DynamoDB.

    Args:
        registration_id: The registration ID to update.
        status: The new export status value.
    """
    table_name = _get_env("DYNAMODB_TABLE_REGISTRATIONS")
    table = _get_dynamodb().Table(table_name)

    try:
        table.update_item(
            Key={"registrationId": registration_id},
            UpdateExpression="SET exportStatus = :status",
            ExpressionAttributeValues={":status": status},
        )
        logger.info(
            f"Updated exportStatus to '{status}' for registration {registration_id}"
        )
    except ClientError as e:
        logger.error(
            f"Failed to update exportStatus for {registration_id}: {e}"
        )


def lambda_handler(event, context):
    """
    Main Lambda handler for DynamoDB Stream trigger on Registrations table.

    Processes INSERT events and appends registration data to Google Sheets.
    Retries up to 3 times with 2-second delay on Sheets API failure.
    If all retries fail, marks the registration as 'exportPending'.
    """
    logger.info(f"Received {len(event.get('Records', []))} stream record(s)")

    for stream_record in event.get("Records", []):
        # Only process INSERT events (new registrations)
        event_name = stream_record.get("eventName", "")
        if event_name != "INSERT":
            logger.info(f"Skipping non-INSERT event: {event_name}")
            continue

        # Extract the new image from the stream record
        dynamodb_data = stream_record.get("dynamodb", {})
        new_image = dynamodb_data.get("NewImage")

        if not new_image:
            logger.warning("INSERT event with no NewImage, skipping")
            continue

        # Parse the stream record into a flat dict
        registration = _parse_stream_record(new_image)
        registration_id = registration.get("registrationId", "unknown")

        logger.info(f"Processing export for registration: {registration_id}")

        # Build the 16-column export row
        row = _registration_to_export_row(registration)

        # Authenticate with Google Sheets API
        try:
            credentials = _get_google_credentials()
            service = _build_sheets_service(credentials)
        except Exception as e:
            logger.error(
                f"Failed to authenticate with Google Sheets API: {e}"
            )
            _update_export_status(registration_id, "exportPending")
            continue

        # Append to Google Sheets with retry logic
        spreadsheet_id = _get_env("GOOGLE_SHEETS_SPREADSHEET_ID")
        export_success = False

        for attempt in range(1, MAX_RETRIES + 1):
            logger.info(
                f"Sheets API attempt {attempt}/{MAX_RETRIES} "
                f"for registration {registration_id}"
            )
            if _append_to_sheets(service, spreadsheet_id, row):
                export_success = True
                logger.info(
                    f"Successfully exported registration {registration_id} "
                    f"to Google Sheets on attempt {attempt}"
                )
                break
            else:
                if attempt < MAX_RETRIES:
                    logger.warning(
                        f"Sheets API attempt {attempt} failed for "
                        f"{registration_id}, retrying in {RETRY_DELAY_SECONDS}s..."
                    )
                    time.sleep(RETRY_DELAY_SECONDS)

        # Update export status based on result
        if export_success:
            _update_export_status(registration_id, "exported")
        else:
            logger.error(
                f"All {MAX_RETRIES} retry attempts failed for "
                f"registration {registration_id}. Marking as exportPending."
            )
            _update_export_status(registration_id, "exportPending")

    return {"statusCode": 200, "body": "Stream processing complete"}
