"""
Lambda handler for the csvExport endpoint.

Accepts GET request (API key authentication handled by API Gateway),
scans the Registrations DynamoDB table with pagination, and returns
a CSV file containing all registrations with the 16-column structure.

Uses the Registration model's to_export_row() method for consistent
column structure with Google Sheets export.

Environment Variables:
    DYNAMODB_TABLE_REGISTRATIONS: DynamoDB table name for registrations
"""

import csv
import io
import logging
import os
import sys

import boto3

# Add project root to path for shared module imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from shared.models import Registration

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# CORS headers applied to all responses
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
    "Access-Control-Allow-Methods": "GET,OPTIONS",
}

# CSV column headers matching the 16-column export structure
CSV_HEADERS = [
    "Registration ID",
    "Center",
    "Full Name",
    "Date of Birth",
    "Age",
    "Contact Number",
    "Email",
    "Playing Role",
    "Batting Style",
    "Bowling Style",
    "Previous Experience",
    "T-Shirt Size",
    "T-Shirt Number",
    "UPI Transaction Ref",
    "Payment Amount",
    "Registration Timestamp",
]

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


def _build_response(status_code: int, body: str, content_type: str = "application/json", extra_headers: dict = None) -> dict:
    """Build an API Gateway proxy response with CORS headers."""
    headers = {**CORS_HEADERS, "Content-Type": content_type}
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": body,
    }


def _scan_all_registrations(table) -> list:
    """
    Scan the Registrations table with pagination to retrieve all items.

    Uses LastEvaluatedKey for paginated scanning to handle large datasets.
    """
    items = []
    scan_kwargs = {}

    while True:
        response = table.scan(**scan_kwargs)
        items.extend(response.get("Items", []))

        # Check if there are more pages
        last_evaluated_key = response.get("LastEvaluatedKey")
        if not last_evaluated_key:
            break

        scan_kwargs["ExclusiveStartKey"] = last_evaluated_key

    return items


def lambda_handler(event, context):
    """
    Main Lambda handler for GET /export/csv.

    Scans all registrations from DynamoDB and returns a CSV file
    with appropriate content headers for download.

    API key authentication is validated by API Gateway before
    this handler is invoked.
    """
    # Handle OPTIONS preflight
    if event.get("httpMethod") == "OPTIONS":
        return _build_response(200, "")

    try:
        # Get table reference
        registrations_table_name = _get_env("DYNAMODB_TABLE_REGISTRATIONS")
        dynamodb = _get_dynamodb()
        registrations_table = dynamodb.Table(registrations_table_name)

        # Scan all registrations with pagination
        items = _scan_all_registrations(registrations_table)

        # Generate CSV content
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header row
        writer.writerow(CSV_HEADERS)

        # Write data rows using Registration model's to_export_row() method
        for item in items:
            registration = Registration.from_dynamodb_item(item)
            row = registration.to_export_row()
            writer.writerow(row)

        csv_content = output.getvalue()
        output.close()

        return _build_response(
            status_code=200,
            body=csv_content,
            content_type="text/csv",
            extra_headers={
                "Content-Disposition": "attachment; filename=registrations.csv",
            },
        )

    except EnvironmentError as e:
        logger.error(f"Configuration error: {e}")
        return _build_response(500, '{"error": "Internal server configuration error"}')
    except Exception as e:
        logger.error(f"Failed to export CSV: {e}")
        return _build_response(500, '{"error": "Failed to export registrations"}')
