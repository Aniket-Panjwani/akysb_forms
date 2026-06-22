"""
Integration verification tests for the DynamoDB Stream → Export Lambda → Sheets/CSV flow.

Validates:
- SAM template correctly wires DynamoDB Stream to exportToSheets Lambda (INSERT events only)
- exportToSheets Lambda receives and processes INSERT events from Registrations table
- CSV export endpoint returns correct 16-column data format
- Both export paths (Sheets and CSV) produce consistent column structure

Requirements: 11.1, 11.2, 11.5
"""

import csv
import io
import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from backend.lambdas.export_to_sheets.handler import (
    _parse_stream_record,
    _registration_to_export_row,
    lambda_handler as export_to_sheets_handler,
)
from backend.lambdas.csv_export.handler import lambda_handler as csv_export_handler
from backend.shared.models import Registration, Documents


# ============================================================
# Test Data: Simulates a DynamoDB Stream INSERT event
# ============================================================

SAMPLE_STREAM_NEW_IMAGE = {
    "registrationId": {"S": "BPL-2025-0042"},
    "center": {"S": "Andheri Sports Club"},
    "fullName": {"S": "Rahul Kumar"},
    "dateOfBirth": {"S": "1988-03-25"},
    "age": {"N": "37"},
    "contactNumber": {"S": "+919876543210"},
    "email": {"S": "rahul.kumar@example.com"},
    "playingRole": {"S": "All-Rounder"},
    "battingStyle": {"S": "Right-Handed"},
    "bowlingStyle": {"S": "Right Arm Pace"},
    "previousExperience": {"S": "Played corporate cricket for 5 years"},
    "tShirtSize": {"S": "L"},
    "tShirtNumber": {"N": "7"},
    "upiTransactionRef": {"S": "BPL-TXN-abc12345"},
    "paymentAmount": {"N": "1500"},
    "registrationTimestamp": {"S": "2025-01-20T14:30:00+05:30"},
}

SAMPLE_DYNAMODB_STREAM_EVENT = {
    "Records": [
        {
            "eventID": "1234567890",
            "eventName": "INSERT",
            "eventVersion": "1.1",
            "eventSource": "aws:dynamodb",
            "awsRegion": "ap-south-1",
            "dynamodb": {
                "Keys": {
                    "registrationId": {"S": "BPL-2025-0042"}
                },
                "NewImage": SAMPLE_STREAM_NEW_IMAGE,
                "SequenceNumber": "111",
                "SizeBytes": 512,
                "StreamViewType": "NEW_IMAGE",
            },
            "eventSourceARN": "arn:aws:dynamodb:ap-south-1:123456789012:table/BPL-Registrations/stream/2025-01-01T00:00:00.000",
        }
    ]
}

SAMPLE_REGISTRATION_ITEM = {
    "registrationId": "BPL-2025-0042",
    "center": "Andheri Sports Club",
    "fullName": "Rahul Kumar",
    "dateOfBirth": "1988-03-25",
    "age": 37,
    "contactNumber": "+919876543210",
    "countryCode": "+91",
    "email": "rahul.kumar@example.com",
    "playingRole": "All-Rounder",
    "battingStyle": "Right-Handed",
    "bowlingStyle": "Right Arm Pace",
    "previousExperience": "Played corporate cricket for 5 years",
    "tShirtSize": "L",
    "tShirtNumber": 7,
    "gradingConsent": True,
    "termsConsent": True,
    "upiTransactionRef": "BPL-TXN-abc12345",
    "paymentAmount": 1500,
    "paymentStatus": "success",
    "registrationTimestamp": "2025-01-20T14:30:00+05:30",
    "documents": {
        "dobProof": "registrations/BPL-2025-0042/dob-proof.png",
        "recentPhoto": "registrations/BPL-2025-0042/photo.jpg",
        "addressProof": "registrations/BPL-2025-0042/address-proof.pdf",
    },
    "exportStatus": "exported",
    "emailStatus": "sent",
    "emailRetryCount": 0,
}

# Expected 16-column export structure
EXPECTED_COLUMNS = [
    "BPL-2025-0042",                       # Registration ID
    "Andheri Sports Club",                  # Center
    "Rahul Kumar",                          # Full Name
    "1988-03-25",                           # Date of Birth
    37,                                      # Age
    "+919876543210",                         # Contact Number
    "rahul.kumar@example.com",              # Email
    "All-Rounder",                          # Playing Role
    "Right-Handed",                         # Batting Style
    "Right Arm Pace",                       # Bowling Style
    "Played corporate cricket for 5 years",  # Previous Experience
    "L",                                     # T-Shirt Size
    7,                                       # T-Shirt Number
    "BPL-TXN-abc12345",                     # UPI Transaction Ref
    1500,                                    # Payment Amount
    "2025-01-20T14:30:00+05:30",            # Registration Timestamp
]


# ============================================================
# SAM Template Verification Tests
# ============================================================

class TestSAMTemplateWiring:
    """Verify SAM template has correct DynamoDB Stream → Lambda wiring."""

    @pytest.fixture(autouse=True)
    def load_template(self):
        """Load and parse the SAM template with CloudFormation tag support."""
        import yaml

        # Custom loader that handles CloudFormation intrinsic functions
        class CFNLoader(yaml.SafeLoader):
            pass

        # Register constructors for all CloudFormation intrinsic functions
        cfn_tags = [
            "!Ref", "!Sub", "!GetAtt", "!Join", "!Select", "!Split",
            "!If", "!Equals", "!Not", "!And", "!Or", "!FindInMap",
            "!Base64", "!Cidr", "!ImportValue", "!GetAZs",
        ]

        def _construct_cfn_tag(loader, tag, node):
            """Generic constructor that preserves tag info as a dict."""
            if isinstance(node, yaml.ScalarNode):
                return {tag: loader.construct_scalar(node)}
            elif isinstance(node, yaml.SequenceNode):
                return {tag: loader.construct_sequence(node)}
            elif isinstance(node, yaml.MappingNode):
                return {tag: loader.construct_mapping(node)}

        for tag in cfn_tags:
            CFNLoader.add_multi_constructor(
                tag,
                lambda loader, suffix, node, t=tag: _construct_cfn_tag(loader, t, node),
            )

        template_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "infrastructure", "template.yaml"
        )
        with open(template_path, "r") as f:
            self.template = yaml.load(f, Loader=CFNLoader)

    def test_registrations_table_has_stream_enabled(self):
        """Verify RegistrationsTable has DynamoDB Streams enabled with NEW_IMAGE."""
        table = self.template["Resources"]["RegistrationsTable"]
        stream_spec = table["Properties"]["StreamSpecification"]
        assert stream_spec["StreamViewType"] == "NEW_IMAGE"

    def test_export_function_has_dynamodb_stream_event(self):
        """Verify ExportToSheetsFunction has a DynamoDB event source."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        events = func["Properties"]["Events"]
        assert "DynamoDBStream" in events

        stream_event = events["DynamoDBStream"]
        assert stream_event["Type"] == "DynamoDB"

    def test_stream_event_references_registrations_table(self):
        """Verify the event source uses the RegistrationsTable stream ARN."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        stream_props = func["Properties"]["Events"]["DynamoDBStream"]["Properties"]

        # SAM template uses !GetAtt which resolves to a dict with our custom loader
        stream_ref = stream_props["Stream"]
        assert stream_ref is not None
        # Should reference RegistrationsTable.StreamArn
        assert "!GetAtt" in stream_ref
        assert "RegistrationsTable.StreamArn" in stream_ref["!GetAtt"]

    def test_stream_event_starting_position(self):
        """Verify StartingPosition is TRIM_HORIZON (process from beginning)."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        stream_props = func["Properties"]["Events"]["DynamoDBStream"]["Properties"]
        assert stream_props["StartingPosition"] == "TRIM_HORIZON"

    def test_stream_event_batch_size(self):
        """Verify BatchSize is 1 for individual record processing."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        stream_props = func["Properties"]["Events"]["DynamoDBStream"]["Properties"]
        assert stream_props["BatchSize"] == 1

    def test_stream_event_filters_insert_only(self):
        """Verify FilterCriteria only passes INSERT events."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        stream_props = func["Properties"]["Events"]["DynamoDBStream"]["Properties"]

        filter_criteria = stream_props["FilterCriteria"]
        filters = filter_criteria["Filters"]
        assert len(filters) == 1

        pattern = json.loads(filters[0]["Pattern"])
        assert pattern == {"eventName": ["INSERT"]}

    def test_export_function_has_dynamodb_crud_policy(self):
        """Verify ExportToSheetsFunction has DynamoDB access for updating exportStatus."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        policies = func["Properties"]["Policies"]
        dynamo_policies = [
            p for p in policies if "DynamoDBCrudPolicy" in p
        ]
        assert len(dynamo_policies) > 0

    def test_export_function_has_google_sheets_env_vars(self):
        """Verify ExportToSheetsFunction has Google Sheets configuration."""
        func = self.template["Resources"]["ExportToSheetsFunction"]
        env_vars = func["Properties"]["Environment"]["Variables"]
        assert "GOOGLE_SHEETS_CREDENTIALS" in env_vars
        assert "GOOGLE_SHEETS_SPREADSHEET_ID" in env_vars

    def test_csv_export_function_has_api_key_auth(self):
        """Verify CsvExportFunction requires API key authentication."""
        func = self.template["Resources"]["CsvExportFunction"]
        events = func["Properties"]["Events"]
        api_event = events["ApiEvent"]
        assert api_event["Properties"]["Auth"]["ApiKeyRequired"] is True

    def test_csv_export_function_has_read_policy(self):
        """Verify CsvExportFunction has DynamoDB read access."""
        func = self.template["Resources"]["CsvExportFunction"]
        policies = func["Properties"]["Policies"]
        read_policies = [
            p for p in policies if "DynamoDBReadPolicy" in p
        ]
        assert len(read_policies) > 0

    def test_csv_export_endpoint_is_get(self):
        """Verify CSV export uses GET method on /export/csv path."""
        func = self.template["Resources"]["CsvExportFunction"]
        api_event = func["Properties"]["Events"]["ApiEvent"]["Properties"]
        assert api_event["Path"] == "/export/csv"
        assert api_event["Method"] == "GET"


# ============================================================
# Stream → Export Lambda Processing Tests
# ============================================================

class TestStreamToExportFlow:
    """Test end-to-end flow from DynamoDB Stream event to export row."""

    def test_stream_record_parsed_to_registration_data(self):
        """Verify DynamoDB Stream INSERT record is correctly parsed."""
        parsed = _parse_stream_record(SAMPLE_STREAM_NEW_IMAGE)

        assert parsed["registrationId"] == "BPL-2025-0042"
        assert parsed["center"] == "Andheri Sports Club"
        assert parsed["fullName"] == "Rahul Kumar"
        assert parsed["dateOfBirth"] == "1988-03-25"
        assert parsed["age"] == 37
        assert parsed["contactNumber"] == "+919876543210"
        assert parsed["email"] == "rahul.kumar@example.com"
        assert parsed["playingRole"] == "All-Rounder"
        assert parsed["battingStyle"] == "Right-Handed"
        assert parsed["bowlingStyle"] == "Right Arm Pace"
        assert parsed["previousExperience"] == "Played corporate cricket for 5 years"
        assert parsed["tShirtSize"] == "L"
        assert parsed["tShirtNumber"] == 7
        assert parsed["upiTransactionRef"] == "BPL-TXN-abc12345"
        assert parsed["paymentAmount"] == 1500
        assert parsed["registrationTimestamp"] == "2025-01-20T14:30:00+05:30"

    def test_parsed_registration_produces_16_column_row(self):
        """Verify export row has exactly 16 columns in correct order."""
        parsed = _parse_stream_record(SAMPLE_STREAM_NEW_IMAGE)
        row = _registration_to_export_row(parsed)

        assert len(row) == 16
        assert row == EXPECTED_COLUMNS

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
    def test_full_stream_event_triggers_sheets_append(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        """Verify a DynamoDB Stream INSERT event triggers Google Sheets append."""
        mock_creds.return_value = MagicMock()
        mock_service.return_value = MagicMock()
        mock_append.return_value = True

        result = export_to_sheets_handler(SAMPLE_DYNAMODB_STREAM_EVENT, None)

        assert result["statusCode"] == 200
        mock_append.assert_called_once()

        # Verify the row passed to sheets has 16 columns
        call_args = mock_append.call_args
        row_arg = call_args[0][2]  # Third positional arg is the row
        assert len(row_arg) == 16
        assert row_arg[0] == "BPL-2025-0042"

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
    def test_modify_event_does_not_trigger_export(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        """Verify MODIFY events are skipped (only INSERT should trigger export)."""
        modify_event = {
            "Records": [
                {
                    "eventName": "MODIFY",
                    "dynamodb": {
                        "NewImage": SAMPLE_STREAM_NEW_IMAGE,
                    },
                }
            ]
        }

        result = export_to_sheets_handler(modify_event, None)

        assert result["statusCode"] == 200
        mock_creds.assert_not_called()
        mock_append.assert_not_called()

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
    def test_remove_event_does_not_trigger_export(
        self, mock_creds, mock_service, mock_append, mock_update_status
    ):
        """Verify REMOVE events are skipped."""
        remove_event = {
            "Records": [
                {
                    "eventName": "REMOVE",
                    "dynamodb": {
                        "OldImage": SAMPLE_STREAM_NEW_IMAGE,
                    },
                }
            ]
        }

        result = export_to_sheets_handler(remove_event, None)

        assert result["statusCode"] == 200
        mock_creds.assert_not_called()
        mock_append.assert_not_called()


# ============================================================
# CSV Export Endpoint Verification Tests
# ============================================================

class TestCsvExportFormat:
    """Verify CSV export returns correct 16-column format."""

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    @patch.dict(
        "os.environ",
        {"DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations"},
    )
    def test_csv_export_returns_csv_content_type(self, mock_dynamodb):
        """Verify CSV export response has text/csv Content-Type."""
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": []}
        mock_dynamodb.return_value.Table.return_value = mock_table

        event = {"httpMethod": "GET"}
        result = csv_export_handler(event, None)

        assert result["statusCode"] == 200
        assert result["headers"]["Content-Type"] == "text/csv"
        assert "attachment" in result["headers"]["Content-Disposition"]

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    @patch.dict(
        "os.environ",
        {"DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations"},
    )
    def test_csv_export_has_16_column_header(self, mock_dynamodb):
        """Verify CSV output has exactly 16 column headers."""
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": []}
        mock_dynamodb.return_value.Table.return_value = mock_table

        event = {"httpMethod": "GET"}
        result = csv_export_handler(event, None)

        reader = csv.reader(io.StringIO(result["body"]))
        headers = next(reader)
        assert len(headers) == 16

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    @patch.dict(
        "os.environ",
        {"DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations"},
    )
    def test_csv_export_data_row_has_16_columns(self, mock_dynamodb):
        """Verify each data row in CSV has exactly 16 columns."""
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}
        mock_dynamodb.return_value.Table.return_value = mock_table

        event = {"httpMethod": "GET"}
        result = csv_export_handler(event, None)

        reader = csv.reader(io.StringIO(result["body"]))
        headers = next(reader)  # Skip header row
        data_row = next(reader)
        assert len(data_row) == 16

    @patch("backend.lambdas.csv_export.handler._get_dynamodb")
    @patch.dict(
        "os.environ",
        {"DYNAMODB_TABLE_REGISTRATIONS": "BPL-Registrations"},
    )
    def test_csv_export_column_order_matches_spec(self, mock_dynamodb):
        """Verify CSV columns follow the specified order from requirements."""
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": [SAMPLE_REGISTRATION_ITEM]}
        mock_dynamodb.return_value.Table.return_value = mock_table

        event = {"httpMethod": "GET"}
        result = csv_export_handler(event, None)

        reader = csv.reader(io.StringIO(result["body"]))
        headers = next(reader)
        data_row = next(reader)

        # Verify column order matches requirement 11.2
        assert data_row[0] == "BPL-2025-0042"                       # Registration ID
        assert data_row[1] == "Andheri Sports Club"                  # Center
        assert data_row[2] == "Rahul Kumar"                          # Full Name
        assert data_row[3] == "1988-03-25"                           # Date of Birth
        assert data_row[4] == "37"                                   # Age (CSV string)
        assert data_row[5] == "+919876543210"                        # Contact Number
        assert data_row[6] == "rahul.kumar@example.com"              # Email
        assert data_row[7] == "All-Rounder"                          # Playing Role
        assert data_row[8] == "Right-Handed"                         # Batting Style
        assert data_row[9] == "Right Arm Pace"                       # Bowling Style
        assert data_row[10] == "Played corporate cricket for 5 years"  # Previous Experience
        assert data_row[11] == "L"                                   # T-Shirt Size
        assert data_row[12] == "7"                                   # T-Shirt Number (CSV string)
        assert data_row[13] == "BPL-TXN-abc12345"                    # UPI Transaction Ref
        assert data_row[14] == "1500"                                # Payment Amount (CSV string)
        assert data_row[15] == "2025-01-20T14:30:00+05:30"           # Registration Timestamp


# ============================================================
# Column Consistency Tests (Sheets vs CSV)
# ============================================================

class TestExportColumnConsistency:
    """Verify Sheets export and CSV export produce identical column structures."""

    def test_sheets_and_csv_export_same_column_count(self):
        """Both export paths produce exactly 16 columns."""
        # Sheets export path (from stream record)
        parsed = _parse_stream_record(SAMPLE_STREAM_NEW_IMAGE)
        sheets_row = _registration_to_export_row(parsed)

        # CSV export path (from DynamoDB item)
        registration = Registration.from_dynamodb_item(SAMPLE_REGISTRATION_ITEM)
        csv_row = registration.to_export_row()

        assert len(sheets_row) == 16
        assert len(csv_row) == 16

    def test_sheets_and_csv_export_same_column_order(self):
        """Both export paths produce columns in the same order."""
        # Sheets export path
        parsed = _parse_stream_record(SAMPLE_STREAM_NEW_IMAGE)
        sheets_row = _registration_to_export_row(parsed)

        # CSV export path
        registration = Registration.from_dynamodb_item(SAMPLE_REGISTRATION_ITEM)
        csv_row = registration.to_export_row()

        # Compare each column (both should have same data)
        assert sheets_row[0] == csv_row[0]   # Registration ID
        assert sheets_row[1] == csv_row[1]   # Center
        assert sheets_row[2] == csv_row[2]   # Full Name
        assert sheets_row[3] == csv_row[3]   # Date of Birth
        assert sheets_row[4] == csv_row[4]   # Age
        assert sheets_row[5] == csv_row[5]   # Contact Number
        assert sheets_row[6] == csv_row[6]   # Email
        assert sheets_row[7] == csv_row[7]   # Playing Role
        assert sheets_row[8] == csv_row[8]   # Batting Style
        assert sheets_row[9] == csv_row[9]   # Bowling Style
        assert sheets_row[10] == csv_row[10]  # Previous Experience
        assert sheets_row[11] == csv_row[11]  # T-Shirt Size
        assert sheets_row[12] == csv_row[12]  # T-Shirt Number
        assert sheets_row[13] == csv_row[13]  # UPI Transaction Ref
        assert sheets_row[14] == csv_row[14]  # Payment Amount
        assert sheets_row[15] == csv_row[15]  # Registration Timestamp

    def test_column_headers_match_expected_labels(self):
        """Verify CSV headers match the requirement 11.2 column definitions."""
        from backend.lambdas.csv_export.handler import CSV_HEADERS

        expected_headers = [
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
        assert CSV_HEADERS == expected_headers
