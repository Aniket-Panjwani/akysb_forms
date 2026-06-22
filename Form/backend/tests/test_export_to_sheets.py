"""
Unit tests for the exportToSheets Lambda handler.

Tests DynamoDB Stream parsing, export row construction, retry logic,
and exportStatus update on failure.
"""

import json
from unittest.mock import MagicMock, patch, call

import pytest

from backend.lambdas.export_to_sheets.handler import (
    _parse_dynamodb_stream_value,
    _parse_stream_record,
    _registration_to_export_row,
    lambda_handler,
)


class TestParseDynamoDBStreamValue:
    """Tests for DynamoDB Stream typed attribute parsing."""

    def test_parse_string(self):
        assert _parse_dynamodb_stream_value({"S": "hello"}) == "hello"

    def test_parse_number_integer(self):
        assert _parse_dynamodb_stream_value({"N": "42"}) == 42

    def test_parse_number_float(self):
        assert _parse_dynamodb_stream_value({"N": "3.14"}) == 3.14

    def test_parse_boolean_true(self):
        assert _parse_dynamodb_stream_value({"BOOL": True}) is True

    def test_parse_boolean_false(self):
        assert _parse_dynamodb_stream_value({"BOOL": False}) is False

    def test_parse_null(self):
        assert _parse_dynamodb_stream_value({"NULL": True}) is None

    def test_parse_map(self):
        value = {"M": {"key1": {"S": "val1"}, "key2": {"N": "10"}}}
        result = _parse_dynamodb_stream_value(value)
        assert result == {"key1": "val1", "key2": 10}

    def test_parse_list(self):
        value = {"L": [{"S": "a"}, {"N": "1"}, {"BOOL": True}]}
        result = _parse_dynamodb_stream_value(value)
        assert result == ["a", 1, True]


class TestParseStreamRecord:
    """Tests for parsing a full DynamoDB Stream NewImage record."""

    def test_parse_full_registration_record(self):
        new_image = {
            "registrationId": {"S": "BPL-2025-0001"},
            "center": {"S": "Center 5"},
            "fullName": {"S": "John Smith"},
            "dateOfBirth": {"S": "1985-06-15"},
            "age": {"N": "39"},
            "contactNumber": {"S": "+919876543210"},
            "email": {"S": "john@example.com"},
            "playingRole": {"S": "All-Rounder"},
            "battingStyle": {"S": "Right-Handed"},
            "bowlingStyle": {"S": "Right Arm Pace"},
            "previousExperience": {"S": "Club level 5 years"},
            "tShirtSize": {"S": "L"},
            "tShirtNumber": {"N": "7"},
            "upiTransactionRef": {"S": "BPL-TXN-abc123"},
            "paymentAmount": {"N": "1500"},
            "registrationTimestamp": {"S": "2025-01-15T10:30:00+00:00"},
        }

        result = _parse_stream_record(new_image)

        assert result["registrationId"] == "BPL-2025-0001"
        assert result["center"] == "Center 5"
        assert result["fullName"] == "John Smith"
        assert result["dateOfBirth"] == "1985-06-15"
        assert result["age"] == 39
        assert result["contactNumber"] == "+919876543210"
        assert result["email"] == "john@example.com"
        assert result["playingRole"] == "All-Rounder"
        assert result["battingStyle"] == "Right-Handed"
        assert result["bowlingStyle"] == "Right Arm Pace"
        assert result["previousExperience"] == "Club level 5 years"
        assert result["tShirtSize"] == "L"
        assert result["tShirtNumber"] == 7
        assert result["upiTransactionRef"] == "BPL-TXN-abc123"
        assert result["paymentAmount"] == 1500
        assert result["registrationTimestamp"] == "2025-01-15T10:30:00+00:00"


class TestRegistrationToExportRow:
    """Tests for the 16-column export row construction."""

    def test_export_row_has_16_columns(self):
        registration = {
            "registrationId": "BPL-2025-0001",
            "center": "Center 5",
            "fullName": "John Smith",
            "dateOfBirth": "1985-06-15",
            "age": 39,
            "contactNumber": "+919876543210",
            "email": "john@example.com",
            "playingRole": "All-Rounder",
            "battingStyle": "Right-Handed",
            "bowlingStyle": "Right Arm Pace",
            "previousExperience": "Club level 5 years",
            "tShirtSize": "L",
            "tShirtNumber": 7,
            "upiTransactionRef": "BPL-TXN-abc123",
            "paymentAmount": 1500,
            "registrationTimestamp": "2025-01-15T10:30:00+00:00",
        }

        row = _registration_to_export_row(registration)

        assert len(row) == 16

    def test_export_row_correct_order(self):
        registration = {
            "registrationId": "BPL-2025-0001",
            "center": "Center 5",
            "fullName": "John Smith",
            "dateOfBirth": "1985-06-15",
            "age": 39,
            "contactNumber": "+919876543210",
            "email": "john@example.com",
            "playingRole": "All-Rounder",
            "battingStyle": "Right-Handed",
            "bowlingStyle": "Right Arm Pace",
            "previousExperience": "Club level 5 years",
            "tShirtSize": "L",
            "tShirtNumber": 7,
            "upiTransactionRef": "BPL-TXN-abc123",
            "paymentAmount": 1500,
            "registrationTimestamp": "2025-01-15T10:30:00+00:00",
        }

        row = _registration_to_export_row(registration)

        assert row[0] == "BPL-2025-0001"      # registration ID
        assert row[1] == "Center 5"            # center
        assert row[2] == "John Smith"          # full name
        assert row[3] == "1985-06-15"          # DOB
        assert row[4] == 39                    # age
        assert row[5] == "+919876543210"       # contact number
        assert row[6] == "john@example.com"    # email
        assert row[7] == "All-Rounder"         # playing role
        assert row[8] == "Right-Handed"        # batting style
        assert row[9] == "Right Arm Pace"      # bowling style
        assert row[10] == "Club level 5 years"  # previous experience
        assert row[11] == "L"                  # t-shirt size
        assert row[12] == 7                    # t-shirt number
        assert row[13] == "BPL-TXN-abc123"    # UPI transaction ref
        assert row[14] == 1500                 # payment amount
        assert row[15] == "2025-01-15T10:30:00+00:00"  # registration timestamp

    def test_export_row_with_missing_fields_uses_defaults(self):
        registration = {"registrationId": "BPL-2025-0002"}

        row = _registration_to_export_row(registration)

        assert len(row) == 16
        assert row[0] == "BPL-2025-0002"
        assert row[1] == ""   # missing center defaults to empty
        assert row[4] == 0    # missing age defaults to 0
        assert row[12] == 0   # missing tShirtNumber defaults to 0
        assert row[14] == 0   # missing paymentAmount defaults to 0


class TestLambdaHandler:
    """Tests for the full Lambda handler logic."""

    def _make_stream_event(self, event_name="INSERT", new_image=None):
        """Helper to build a DynamoDB Stream event."""
        if new_image is None:
            new_image = {
                "registrationId": {"S": "BPL-2025-0001"},
                "center": {"S": "Center 5"},
                "fullName": {"S": "John Smith"},
                "dateOfBirth": {"S": "1985-06-15"},
                "age": {"N": "39"},
                "contactNumber": {"S": "+919876543210"},
                "email": {"S": "john@example.com"},
                "playingRole": {"S": "All-Rounder"},
                "battingStyle": {"S": "Right-Handed"},
                "bowlingStyle": {"S": "Right Arm Pace"},
                "previousExperience": {"S": "Club level"},
                "tShirtSize": {"S": "L"},
                "tShirtNumber": {"N": "7"},
                "upiTransactionRef": {"S": "BPL-TXN-abc123"},
                "paymentAmount": {"N": "1500"},
                "registrationTimestamp": {"S": "2025-01-15T10:30:00+00:00"},
            }

        return {
            "Records": [
                {
                    "eventName": event_name,
                    "dynamodb": {
                        "NewImage": new_image,
                    },
                }
            ]
        }

    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._append_to_sheets")
    @patch("backend.lambdas.export_to_sheets.handler._build_sheets_service")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_successful_export(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        mock_creds.return_value = MagicMock()
        mock_service.return_value = MagicMock()
        mock_append.return_value = True

        event = self._make_stream_event()
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        mock_append.assert_called_once()
        mock_update_status.assert_called_once_with("BPL-2025-0001", "exported")

    @patch("backend.lambdas.export_to_sheets.handler.time.sleep")
    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._append_to_sheets")
    @patch("backend.lambdas.export_to_sheets.handler._build_sheets_service")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_retry_on_failure_then_success(
        self, mock_creds, mock_service, mock_append, mock_update_status, mock_sleep
    ):
        """Test that the handler retries and succeeds on second attempt."""
        mock_creds.return_value = MagicMock()
        mock_service.return_value = MagicMock()
        # Fail first, succeed second
        mock_append.side_effect = [False, True]

        event = self._make_stream_event()
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        assert mock_append.call_count == 2
        mock_sleep.assert_called_once_with(2)
        mock_update_status.assert_called_once_with("BPL-2025-0001", "exported")

    @patch("backend.lambdas.export_to_sheets.handler.time.sleep")
    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._append_to_sheets")
    @patch("backend.lambdas.export_to_sheets.handler._build_sheets_service")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_all_retries_fail_marks_export_pending(
        self, mock_creds, mock_service, mock_append, mock_update_status, mock_sleep
    ):
        """Test that after 3 failures, exportStatus is set to exportPending."""
        mock_creds.return_value = MagicMock()
        mock_service.return_value = MagicMock()
        mock_append.return_value = False  # All attempts fail

        event = self._make_stream_event()
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        assert mock_append.call_count == 3
        # Should sleep between retries (2 times: between 1st-2nd and 2nd-3rd)
        assert mock_sleep.call_count == 2
        mock_update_status.assert_called_once_with("BPL-2025-0001", "exportPending")

    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._append_to_sheets")
    @patch("backend.lambdas.export_to_sheets.handler._build_sheets_service")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_skips_non_insert_events(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        """Test that MODIFY and REMOVE events are skipped."""
        event = self._make_stream_event(event_name="MODIFY")
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        mock_creds.assert_not_called()
        mock_append.assert_not_called()
        mock_update_status.assert_not_called()

    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_auth_failure_marks_export_pending(self, mock_creds, mock_update_status):
        """Test that Google auth failure marks registration as exportPending."""
        mock_creds.side_effect = Exception("Auth failed")

        event = self._make_stream_event()
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        mock_update_status.assert_called_once_with("BPL-2025-0001", "exportPending")

    @patch("backend.lambdas.export_to_sheets.handler._update_export_status")
    @patch("backend.lambdas.export_to_sheets.handler._append_to_sheets")
    @patch("backend.lambdas.export_to_sheets.handler._build_sheets_service")
    @patch("backend.lambdas.export_to_sheets.handler._get_google_credentials")
    @patch.dict(
        "os.environ",
        {
            "GOOGLE_SHEETS_SPREADSHEET_ID": "test-spreadsheet-id",
            "GOOGLE_SHEETS_CREDENTIALS": '{"type": "service_account"}',
            "DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations",
        },
    )
    def test_empty_records_list(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        """Test handler with empty Records list."""
        event = {"Records": []}
        result = lambda_handler(event, None)

        assert result["statusCode"] == 200
        mock_creds.assert_not_called()
        mock_append.assert_not_called()
