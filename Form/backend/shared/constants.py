"""
Shared constants for the Box Premier League Registration System.

Contains allowed file types, max file size, DOB eligibility cutoff,
and field validation rules.
"""

from datetime import date

# File Upload Constants
ALLOWED_FILE_TYPES = [
    "image/png",
    "image/jpeg",
    "application/pdf",
]

MAX_FILE_SIZE_BYTES = 5_242_880  # 5MB

# DOB Eligibility
DOB_ELIGIBILITY_CUTOFF = date(1992, 1, 1)  # Must be on or before this date

# Full Name Validation
FULL_NAME_ALLOWED_CHARS_PATTERN = r"^[a-zA-Z\s.\-']+$"

# Email Validation (RFC 5322 simplified)
EMAIL_PATTERN = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"

# Default Country Code
DEFAULT_COUNTRY_CODE = "+91"

# Phone Validation: minimum and maximum digits (excluding country code)
PHONE_MIN_DIGITS = 7
PHONE_MAX_DIGITS = 15

# India-specific phone validation
INDIA_PHONE_DIGITS = 10

# Playing Roles
PLAYING_ROLES = [
    "Batter",
    "Bowler",
    "All-Rounder",
    "Wicket-Keeper",
]

# Batting Styles
BATTING_STYLES = [
    "Right-Handed",
    "Left-Handed",
]

# Bowling Styles
BOWLING_STYLES = [
    "Right Arm Pace",
    "Left Arm Pace",
    "Right Arm Spin",
    "Left Arm Spin",
    "Right Hand Swing",
    "Left Hand Swing",
    "Not Applicable",
    "All",
]

# T-Shirt Sizes
TSHIRT_SIZES = [
    "XS",
    "S",
    "M",
    "L",
    "XL",
    "XXL",
    "XXXL",
]

# Mandatory Form Fields
MANDATORY_FIELDS = [
    "center",
    "fullName",
    "dateOfBirth",
    "contactNumber",
    "countryCode",
    "email",
    "playingRole",
    "battingStyle",
    "bowlingStyle",
    "tShirtSize",
    "tShirtNumber",
    "gradingConsent",
    "termsConsent",
]

# Document Upload Fields
DOCUMENT_FIELDS = [
    "dobProof",
    "recentPhoto",
    "addressProof",
]

# UPI Deep Link Template
UPI_DEEPLINK_TEMPLATE = "upi://pay?pa={vpa}&pn={name}&am={amount}&cu=INR&tn={ref}"

# Payment Statuses
PAYMENT_STATUS_PENDING = "pending"
PAYMENT_STATUS_SUCCESS = "success"
PAYMENT_STATUS_FAILED = "failed"
PAYMENT_STATUS_EXPIRED = "expired"

# Export Statuses
EXPORT_STATUS_EXPORTED = "exported"
EXPORT_STATUS_PENDING = "exportPending"
EXPORT_STATUS_FAILED = "exportFailed"

# Email Statuses
EMAIL_STATUS_SENT = "sent"
EMAIL_STATUS_PENDING = "pending"
EMAIL_STATUS_FAILED = "failed"

# Sanitization: patterns to strip from user input
SANITIZE_SCRIPT_TAG_PATTERN = r"<script[^>]*>.*?</script>"
SANITIZE_HTML_EVENT_PATTERN = r"\bon\w+\s*="
SANITIZE_NOSQL_OPERATORS = ["$gt", "$gte", "$lt", "$lte", "$ne", "$in", "$nin", "$where", "$regex"]
