"""
Lambda handler for generating pre-signed S3 upload URLs.

Accepts a POST request with file metadata, validates the content type
and file size, generates a session-scoped S3 key, and returns a
pre-signed PUT URL for direct browser-to-S3 upload.
"""

import json
import logging
import os
import uuid

import boto3
from botocore.exceptions import ClientError

from backend.shared.validators import validate_file_metadata

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Environment variables with fallbacks from config
S3_BUCKET = os.environ.get("S3_DOCUMENTS_BUCKET", "bpl-documents")
PRESIGNED_URL_EXPIRY = int(os.environ.get("PRESIGNED_URL_EXPIRY", "600"))

# CORS headers included in all responses
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
}

s3_client = boto3.client("s3")


def build_response(status_code: int, body: dict) -> dict:
    """Build an API Gateway-compatible response with CORS headers."""
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body),
    }


def handler(event, context):
    """
    Generate a pre-signed S3 PUT URL for file upload.

    Expected request body (JSON):
    {
        "fileType": "dobProof" | "recentPhoto" | "addressProof",
        "fileName": "document.pdf",
        "contentType": "application/pdf",
        "fileSize": 1234567
    }

    Returns (JSON):
    {
        "uploadUrl": "https://s3.amazonaws.com/...",
        "fileKey": "temp/{uuid}/document.pdf"
    }
    """
    try:
        # Parse request body
        body = event.get("body")
        if not body:
            return build_response(400, {"error": "Request body is required"})

        if isinstance(body, str):
            body = json.loads(body)

        file_type = body.get("fileType")
        file_name = body.get("fileName")
        content_type = body.get("contentType")
        file_size = body.get("fileSize")

        # Validate required fields
        if not file_name:
            return build_response(400, {"error": "fileName is required"})
        if not content_type:
            return build_response(400, {"error": "contentType is required"})
        if file_size is None:
            return build_response(400, {"error": "fileSize is required"})

        # Validate file size is a valid number
        try:
            file_size = int(file_size)
        except (TypeError, ValueError):
            return build_response(400, {"error": "fileSize must be a valid number"})

        # Validate content type and file size using shared validators
        is_valid, error_message = validate_file_metadata(content_type, file_size)
        if not is_valid:
            return build_response(400, {"error": error_message})

        # Generate session-scoped S3 key: temp/{uuid}/filename
        session_id = str(uuid.uuid4())
        # Sanitize file name to prevent path traversal
        safe_file_name = os.path.basename(file_name)
        file_key = f"temp/{session_id}/{safe_file_name}"

        # Generate pre-signed PUT URL with 10-minute expiry
        upload_url = s3_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": S3_BUCKET,
                "Key": file_key,
                "ContentType": content_type,
            },
            ExpiresIn=PRESIGNED_URL_EXPIRY,
            HttpMethod="PUT",
        )

        logger.info(
            "Generated upload URL for file_key=%s, contentType=%s, fileSize=%d",
            file_key,
            content_type,
            file_size,
        )

        return build_response(200, {
            "uploadUrl": upload_url,
            "fileKey": file_key,
        })

    except json.JSONDecodeError:
        return build_response(400, {"error": "Invalid JSON in request body"})
    except ClientError as e:
        logger.error("S3 error generating pre-signed URL: %s", str(e))
        return build_response(500, {"error": "Failed to generate upload URL"})
    except Exception as e:
        logger.error("Unexpected error: %s", str(e))
        return build_response(500, {"error": "Internal server error"})
