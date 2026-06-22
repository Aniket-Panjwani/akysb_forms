"""
Unit tests for the generateUploadUrl Lambda handler.

Tests cover:
- Successful pre-signed URL generation
- Content type validation (invalid type → 400)
- File size validation (exceeds 5MB → 400)
- Missing required fields → 400
- Invalid JSON body → 400
- S3 client errors → 500
- CORS headers on all responses
"""

import json
from unittest.mock import patch, MagicMock

import pytest
from botocore.exceptions import ClientError

from backend.lambdas.generate_upload_url.handler import handler, CORS_HEADERS


def make_event(body: dict | str | None = None) -> dict:
    """Build a mock API Gateway event with the given body."""
    event = {"body": body}
    if isinstance(body, dict):
        event["body"] = json.dumps(body)
    return event


class TestGenerateUploadUrlSuccess:
    """Tests for successful pre-signed URL generation."""

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_returns_200_with_upload_url_and_file_key(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://s3.amazonaws.com/bucket/key?signed"

        event = make_event({
            "fileType": "dobProof",
            "fileName": "birth-cert.pdf",
            "contentType": "application/pdf",
            "fileSize": 1024000,
        })

        result = handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "uploadUrl" in body
        assert "fileKey" in body
        assert body["uploadUrl"] == "https://s3.amazonaws.com/bucket/key?signed"
        assert body["fileKey"].startswith("temp/")
        assert body["fileKey"].endswith("/birth-cert.pdf")

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_file_key_format_is_temp_uuid_filename(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://example.com/url"

        event = make_event({
            "fileType": "recentPhoto",
            "fileName": "photo.jpeg",
            "contentType": "image/jpeg",
            "fileSize": 500000,
        })

        result = handler(event, None)
        body = json.loads(result["body"])

        parts = body["fileKey"].split("/")
        assert len(parts) == 3
        assert parts[0] == "temp"
        # UUID part - should be a valid uuid4 format
        assert len(parts[1]) == 36
        assert parts[2] == "photo.jpeg"

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_accepts_image_png(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://example.com/url"

        event = make_event({
            "fileType": "addressProof",
            "fileName": "address.png",
            "contentType": "image/png",
            "fileSize": 2000000,
        })

        result = handler(event, None)
        assert result["statusCode"] == 200

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_accepts_max_file_size_5mb(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://example.com/url"

        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "contentType": "application/pdf",
            "fileSize": 5242880,  # exactly 5MB
        })

        result = handler(event, None)
        assert result["statusCode"] == 200


class TestGenerateUploadUrlValidationErrors:
    """Tests for validation error cases (400 responses)."""

    def test_rejects_invalid_content_type(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.txt",
            "contentType": "text/plain",
            "fileSize": 1024,
        })

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "error" in body
        assert "File type" in body["error"] or "type" in body["error"].lower()

    def test_rejects_file_exceeding_5mb(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "big.pdf",
            "contentType": "application/pdf",
            "fileSize": 5242881,  # 1 byte over 5MB
        })

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "error" in body

    def test_rejects_zero_file_size(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "empty.pdf",
            "contentType": "application/pdf",
            "fileSize": 0,
        })

        result = handler(event, None)
        assert result["statusCode"] == 400

    def test_rejects_missing_content_type(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "fileSize": 1024,
        })

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "contentType" in body["error"]

    def test_rejects_missing_file_name(self):
        event = make_event({
            "fileType": "dobProof",
            "contentType": "application/pdf",
            "fileSize": 1024,
        })

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "fileName" in body["error"]

    def test_rejects_missing_file_size(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "contentType": "application/pdf",
        })

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "fileSize" in body["error"]

    def test_rejects_empty_body(self):
        event = make_event(None)

        result = handler(event, None)
        assert result["statusCode"] == 400

    def test_rejects_invalid_json(self):
        event = {"body": "not valid json {{{"}

        result = handler(event, None)
        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert "error" in body

    def test_rejects_invalid_file_size_type(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "contentType": "application/pdf",
            "fileSize": "not_a_number",
        })

        result = handler(event, None)
        assert result["statusCode"] == 400


class TestGenerateUploadUrlServerErrors:
    """Tests for S3 errors (500 responses)."""

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_returns_500_on_s3_client_error(self, mock_s3):
        mock_s3.generate_presigned_url.side_effect = ClientError(
            {"Error": {"Code": "InternalError", "Message": "S3 failure"}},
            "generate_presigned_url",
        )

        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "contentType": "application/pdf",
            "fileSize": 1024,
        })

        result = handler(event, None)
        assert result["statusCode"] == 500
        body = json.loads(result["body"])
        assert "error" in body


class TestCORSHeaders:
    """Tests for CORS header presence on all response types."""

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_success_response_includes_cors_headers(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://example.com/url"

        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.pdf",
            "contentType": "application/pdf",
            "fileSize": 1024,
        })

        result = handler(event, None)
        for key, value in CORS_HEADERS.items():
            assert result["headers"][key] == value

    def test_error_response_includes_cors_headers(self):
        event = make_event({
            "fileType": "dobProof",
            "fileName": "doc.txt",
            "contentType": "text/plain",
            "fileSize": 1024,
        })

        result = handler(event, None)
        for key, value in CORS_HEADERS.items():
            assert result["headers"][key] == value


class TestPathTraversal:
    """Tests for file name sanitization."""

    @patch("backend.lambdas.generate_upload_url.handler.s3_client")
    def test_sanitizes_path_traversal_in_filename(self, mock_s3):
        mock_s3.generate_presigned_url.return_value = "https://example.com/url"

        event = make_event({
            "fileType": "dobProof",
            "fileName": "../../etc/passwd",
            "contentType": "application/pdf",
            "fileSize": 1024,
        })

        result = handler(event, None)
        body = json.loads(result["body"])
        # Should only contain the basename, not path traversal
        assert ".." not in body["fileKey"]
        assert body["fileKey"].endswith("/passwd")
