"""
Shared configuration for the Box Premier League Registration System.

Contains center locations, UPI merchant configuration, SES email configuration,
registration fee amount, and field constraints.
"""

# 16 predefined community center locations
CENTERS = [
    "Center 1",
    "Center 2",
    "Center 3",
    "Center 4",
    "Center 5",
    "Center 6",
    "Center 7",
    "Center 8",
    "Center 9",
    "Center 10",
    "Center 11",
    "Center 12",
    "Center 13",
    "Center 14",
    "Center 15",
    "Center 16",
]

# UPI Merchant Configuration
UPI_MERCHANT_VPA = "merchant@upi"
UPI_MERCHANT_NAME = "Box Premier League"

# Registration fee in INR
REGISTRATION_FEE_AMOUNT = 1500

# AWS SES Configuration
SES_FROM_EMAIL = "noreply@verified-domain.com"

# Session Configuration
SESSION_TTL_SECONDS = 1800  # 30 minutes

# Field Constraints
FULL_NAME_MAX_LENGTH = 100
FULL_NAME_MIN_LENGTH = 1

# DynamoDB Table Names
DYNAMODB_TABLE_TEMP_SESSIONS = "BPL-TempSessions"
DYNAMODB_TABLE_REGISTRATIONS = "BPL-Registrations"
DYNAMODB_TABLE_COUNTERS = "BPL-Counters"

# S3 Configuration
S3_DOCUMENTS_BUCKET = "bpl-documents"
S3_TEMP_PREFIX = "temp/"
S3_REGISTRATIONS_PREFIX = "registrations/"

# Pre-signed URL expiry (seconds)
PRESIGNED_URL_EXPIRY = 600  # 10 minutes

# Registration ID format
REGISTRATION_ID_PREFIX = "BPL"
TRANSACTION_REF_PREFIX = "BPL-TXN"

# Email retry configuration
EMAIL_MAX_RETRIES = 3
EMAIL_RETRY_INTERVAL_SECONDS = 60

# Export retry configuration
EXPORT_MAX_RETRIES = 3
EXPORT_RETRY_DELAY_SECONDS = 2

# Signed URL expiry for document access (seconds)
DOCUMENT_ACCESS_URL_EXPIRY = 3600  # 1 hour
