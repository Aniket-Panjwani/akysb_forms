"""
Unit tests for the csvExport Lambda handler.

Tests cover:
- OPTIONS preflight handling
- Successful CSV generation with correct headers
- Paginated DynamoDB scan
- 16-column export structure using Registration model's to_export_row()
- Error handling (missing env vars, DynamoDB errors)
- Empty table handling
"""

import csv
import io
import json
import os
from unittest.mock import MagicMock, patch

import pytest

# Set environment variables before importing handler
os.environ["DYNAMODB_TABLE_REGISTRATIONS"] = "TestRegistrations"


from backend.lambdas.csv_export.handler import (
    _build_response,
    _get_env,
    _scan_all_registrations,
    lambda_handler,
)


SAMPLE_REGISTRATION_ITEM = {
    "registrationId": "BPL-2025-0001",
    "center": "Center 1",
    "fullName": "Test Player",
    "dateOfBirth": "1985-06-15",
    "age": 39,
    "contactNumber": "+919876543210",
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
    "upiTransactionRef": "BPL-TXN-abc12345",
    "paymentAmount": 1500,
    "paymentStatus": "success",
    "registrationTimestamp": "2025-01-15T10:30:00+00:00",
    "documents": {
        "dobProof": "registrations/BPL-2025-0001/dob-proof.png",
        "recentPhoto": "registrations/BPL-2025-0001/photo.jpg",
        "addressProof": "registrations/BPL-2025-0001/address-proof.pdf",
    },
    "exportStatus": "exported",
    "emailStatus": "sent",
    "emailRetryCount": 0,
}

SAMPLE_REGISTRATION_ITEM_2 = {
    "registrationId": "BPL-2025-0002",
    "center": "Center 5",
    "fullName": "Another Player",
    "dateOfBirth": "1980-03-20",
    "age": 45,
    "contactNumber": "+919988776655",
    "countryCode": "+91",
    "email": "another@example.com",
    "playingRole": "Batter",
    "battingStyle": "Left-Handed",
    "bowlingStyle": "Not Applicable",
    "previousExperience": "10 years state level",
    "tShirtSize": "XL",
    "tShirtNumber": 10,
    "gradingConsent": True,
    "termsConsent": True,
    "upiTransactionRef": "BPL-TXN-def67890",
    "paymentAmount": 1500,
    "paymentStatus": "success",
    "registrationTimestamp": "2025-01-16T14:00:00+00:00",
    "documents": {
        "dobProof": "registrations/BPL-2025-0002/dob-proof.png",
        "recentPhoto": "registrations/BPL-2025-0002/photo.jpg",
        "addressProof": "registrations/BPL-2025-0002/address-proof.pdf",
    },
    "exportStatus": "exported",
    "emailStatus": "sent",
    "emailRetryCount": 0,
}


def _make_event(http_method: str = "GET") -> dict:
    """Create a mock API Gateway event for GET /export/csv."""
    return {
        "httpMethod": http_method,
        "headers": {"X-Api-Key": "test-api-key"},
        "requestContext": {},
    }


class TestBuildResponse:
    """Tests for the _build_response helper."""

    def test_json_response(self):
        resp = _build_response(200, '{"message": "ok"}')
        assert resp["statusCode"] == 200
        assert resp["body"] == '{"message": "ok"}'
        assert resp["headers"]["Content-Type"] == "application/json"
        assert "Access-Control-Allow-Origin" in resp["headers"]

    def test_csv_response_with_extra_headers(self):
        resp = _build_response(
            200,
            "col1,col2\nval1,val2",
            content_type="text/csv",
            extra_headers={"Content-Disposition": "attachment; filename=test.csv"},
        )
        assert resp["headers"]["Content-Type"] == "text/csv"
        assert resp["headers"]["Content-Disposition"] == "attachment; filename=test.csv"

    def test_error_response(self):
        resp = _build_response(500, '{"error": "fail"}')
        assert resp["statusCode"] == 500


class TestGetEnv:
    """Tests for the _get_env helper."""

    def test_returns_existing_env_var(self):
        assert _get_env("DYNAMODB_TABLE_REGISTRATIONS") == "TestRegistrations"

    def test_raises_on_missing_env_var(self):
        with pytest.raises(EnvironmentError):
            _get_env("NONEXISTENT_VAR_12345")


class TestScanAllRegistrations:
    """Tests for the _scan_all_registrations function."""

    def test_single_page_scan(self):
        mock_table = MagicMock()
        mock_table.scan.return_value = {
            "Items": [SAMPLE_REGISTRATION_ITEM],
        }

        items = _scan_all_registrations(mock_table)

        assert len(items) == 1
        assert items[0]["registrationId"] == "BPL-2025-0001"
        mock_table.scan.assert_called_once()

    def test_paginated_scan(self):
        """Test that pagination continues until LastEvaluatedKey is absent."""
        mock_table = MagicMock()
        mock_table.scan.side_effect = [
            {
                "Items": [SAMPLE_REGISTRATION_ITEM],
                "LastEvaluatedKey": {"registrationId": "BPL-2025-0001"},
            },
            {
                "Items": [SAMPLE_REGISTRATION_ITEM_2],
            },
        ]

        items = _scan_all_registrations(mock_table)

        assert len(items) == 2
        assert items[0]["registrationId"] == "BPL-2025-0001"
        assert items[1]["registrationId"] == "BPL-2025-0002"
        assert mock_table.scan.call_count == 2

        # Verify second call used ExclusiveStartKey
        second_call_kwargs = mock_table.scan.call_args_list[1][1]
        assert "ExclusiveStartKey" in second_call_kwargs

    def test_empty_table_scan(self):
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": []}

        items = _scan_all_registrations(mock_table)

        assert len(items) == 0


class TestLambdaHandlerOptions:
    """Tests for OPTIONS preflight handling."""

    def test_options_returns_200(self):
        event = _make_event("OPTIONS")
        resp = lambda_handler(event, None)
        assert resp["statusCode"] == 200


class TestLambdaHandlerSuccess:
    """Tests for successful CSV export."""

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_returns_csv_content_type(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}

        resp = lambda_handler(_make_event(), None)

        assert resp["statusCode"] == 200
        assert resp["headers"]["Content-Type"] == "text/csv"

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_returns_content_disposition_header(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}

        resp = lambda_handler(_make_event(), None)

        assert resp["headers"]["Content-Disposition"] == "attachment; filename=registrations.csv"

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_csv_has_correct_header_row(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": []}

        resp = lambda_handler(_make_event(), None)

        reader = csv.reader(io.StringIO(resp["body"]))
        header_row = next(reader)
        assert len(header_row) == 16
        assert header_row[0] == "Registration ID"
        assert header_row[6] == "Email"
        assert header_row[13] == "UPI Transaction Ref"
        assert header_row[15] == "Registration Timestamp"

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_csv_data_row_has_16_columns(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}

        resp = lambda_handler(_make_event(), None)

        reader = csv.reader(io.StringIO(resp["body"]))
        next(reader)  # Skip header
        data_row = next(reader)
        assert len(data_row) == 16

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_csv_data_row_column_order(self, mock_get_dynamodb):
        """Verify columns match the required 16-column structure."""
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}

        resp = lambda_handler(_make_event(), None)

        reader = csv.reader(io.StringIO(resp["body"]))
        next(reader)  # Skip header
        data_row = next(reader)

        # Verify column order matches Registration.to_export_row()
        assert data_row[0] == "BPL-2025-0001"        # registration ID
        assert data_row[1] == "Center 1"              # center
        assert data_row[2] == "Test Player"           # full name
        assert data_row[3] == "1985-06-15"            # date of birth
        assert data_row[4] == "39"                    # age
        assert data_row[5] == "+919876543210"         # contact number
        assert data_row[6] == "player@example.com"    # email
        assert data_row[7] == "All-Rounder"           # playing role
        assert data_row[8] == "Right-Handed"          # batting style
        assert data_row[9] == "Right Arm Pace"        # bowling style
        assert data_row[10] == "5 years club cricket" # previous experience
        assert data_row[11] == "L"                    # t-shirt size
        assert data_row[12] == "7"                    # t-shirt number
        assert data_row[13] == "BPL-TXN-abc12345"    # UPI transaction ref
        assert data_row[14] == "1500"                 # payment amount
        assert data_row[15] == "2025-01-15T10:30:00+00:00"  # registration timestamp

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_multiple_registrations(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {
            "Items": [SAMPLE_REGISTRATION_ITEM, SAMPLE_REGISTRATION_ITEM_2]
        }

        resp = lambda_handler(_make_event(), None)

        reader = csv.reader(io.StringIO(resp["body"]))
        rows = list(reader)
        assert len(rows) == 3  # 1 header + 2 data rows
        assert rows[1][0] == "BPL-2025-0001"
        assert rows[2][0] == "BPL-2025-0002"

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_empty_table_returns_headers_only(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.return_value = {"Items": []}

        resp = lambda_handler(_make_event(), None)

        assert resp["statusCode"] == 200
        reader = csv.reader(io.StringIO(resp["body"]))
        rows = list(reader)
        assert len(rows) == 1  # Only header row


class TestLambdaHandlerErrors:
    """Tests for error handling."""

    @patch.dict(os.environ, {"DYNAMODB_TABLE_REGISTRATIONS": ""}, clear=False)
    def test_missing_env_var_returns_500(self):
        # Temporarily remove the env var
        old_val = os.environ.pop("DYNAMODB_TABLE_REGISTRATIONS", None)
        try:
            resp = lambda_handler(_make_event(), None)
            assert resp["statusCode"] == 500
            assert "configuration error" in resp["body"].lower()
        finally:
            if old_val:
                os.environ["DYNAMODB_TABLE_REGISTRATIONS"] = old_val

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    def test_dynamodb_error_returns_500(self, mock_get_dynamodb):
        mock_table = MagicMock()
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        mock_get_dynamodb.return_value = mock_dynamodb
        mock_table.scan.side_effect = Exception("DynamoDB connection error")

        resp = lambda_handler(_make_event(), None)

        assert resp["statusCode"] == 500
        assert "error" in resp["body"].lower()
