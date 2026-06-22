"""
Input validation module for the Box Premier League Registration System.

Provides functions for validating form fields, file metadata, and sanitizing
user input against injection attacks.
"""

import re
from datetime import date, datetime
from typing import Tuple

from backend.shared.constants import (
    ALLOWED_FILE_TYPES,
    DOB_ELIGIBILITY_CUTOFF,
    EMAIL_PATTERN,
    FULL_NAME_ALLOWED_CHARS_PATTERN,
    INDIA_PHONE_DIGITS,
    MANDATORY_FIELDS,
    MAX_FILE_SIZE_BYTES,
    PHONE_MAX_DIGITS,
    PHONE_MIN_DIGITS,
    SANITIZE_HTML_EVENT_PATTERN,
    SANITIZE_NOSQL_OPERATORS,
    SANITIZE_SCRIPT_TAG_PATTERN,
)
from backend.shared.config import FULL_NAME_MAX_LENGTH, FULL_NAME_MIN_LENGTH


def validate_full_name(name: str) -> Tuple[bool, str]:
    """
    Validate the player's full name.

    Rules:
    - Must be between 1 and 100 characters (inclusive)
    - Only alphabetic characters, spaces, periods, hyphens, and apostrophes allowed

    Args:
        name: The full name string to validate.

    Returns:
        Tuple of (is_valid, error_message). error_message is empty if valid.
    """
    if not name or not name.strip():
        return False, "Full name is required"

    stripped = name.strip()

    if len(stripped) < FULL_NAME_MIN_LENGTH:
        return False, "Full name must be at least 1 character"

    if len(stripped) > FULL_NAME_MAX_LENGTH:
        return False, f"Full name must not exceed {FULL_NAME_MAX_LENGTH} characters"

    if not re.match(FULL_NAME_ALLOWED_CHARS_PATTERN, stripped):
        return False, "Full name may only contain alphabetic characters, spaces, periods, hyphens, and apostrophes"

    return True, ""


def validate_dob(dob_string: str) -> Tuple[bool, str]:
    """
    Validate the date of birth string.

    Rules:
    - Must be a valid calendar date in ISO format (YYYY-MM-DD)
    - Handles leap years and invalid day/month combinations

    Args:
        dob_string: The date of birth string in ISO format (YYYY-MM-DD).

    Returns:
        Tuple of (is_valid, error_message). error_message is empty if valid.
    """
    if not dob_string or not dob_string.strip():
        return False, "Date of birth is required"

    try:
        parsed_date = datetime.strptime(dob_string.strip(), "%Y-%m-%d").date()
        # Additional check: ensure the string round-trips correctly
        # This catches cases where strptime might be lenient
        if parsed_date.isoformat() != dob_string.strip():
            return False, "Date of birth must be in YYYY-MM-DD format"
        return True, ""
    except (ValueError, TypeError):
        return False, "Date of birth must be a valid calendar date in YYYY-MM-DD format"


def check_eligibility(dob: date) -> bool:
    """
    Check if a player is eligible based on their date of birth.

    A player is eligible if their DOB is on or before 1 January 1992.

    Args:
        dob: The player's date of birth as a date object.

    Returns:
        True if the player is eligible, False otherwise.
    """
    return dob <= DOB_ELIGIBILITY_CUTOFF


def calculate_age(dob: date, reference_date: date) -> int:
    """
    Calculate full years elapsed between a date of birth and a reference date.

    Uses birthday-based age calculation: age increments on the birthday each year.

    Args:
        dob: The date of birth.
        reference_date: The reference date (typically today).

    Returns:
        The number of full years elapsed.
    """
    age = reference_date.year - dob.year

    # If the birthday hasn't occurred yet this year, subtract one
    if (reference_date.month, reference_date.day) < (dob.month, dob.day):
        age -= 1

    return age


def validate_phone(country_code: str, number: str) -> Tuple[bool, str]:
    """
    Validate a phone number based on the country code.

    Rules:
    - For India (+91): exactly 10 digits
    - For other countries: between 7 and 15 digits
    - Number must contain only digits

    Args:
        country_code: The country code string (e.g., "+91").
        number: The phone number string (digits only, without country code).

    Returns:
        Tuple of (is_valid, error_message). error_message is empty if valid.
    """
    if not country_code or not country_code.strip():
        return False, "Country code is required"

    if not number or not number.strip():
        return False, "Phone number is required"

    cleaned_number = number.strip()

    # Check that number contains only digits
    if not cleaned_number.isdigit():
        return False, "Phone number must contain only digits"

    cleaned_code = country_code.strip()

    # India-specific validation
    if cleaned_code == "+91":
        if len(cleaned_number) != INDIA_PHONE_DIGITS:
            return False, f"Indian phone number must be exactly {INDIA_PHONE_DIGITS} digits"
    else:
        # General international validation
        if len(cleaned_number) < PHONE_MIN_DIGITS:
            return False, f"Phone number must be at least {PHONE_MIN_DIGITS} digits"
        if len(cleaned_number) > PHONE_MAX_DIGITS:
            return False, f"Phone number must not exceed {PHONE_MAX_DIGITS} digits"

    return True, ""


def validate_email(email: str) -> Tuple[bool, str]:
    """
    Validate an email address using an RFC 5322 compliant pattern.

    Rules:
    - Must match the email pattern (one @, valid local part, valid domain with dot)

    Args:
        email: The email address string to validate.

    Returns:
        Tuple of (is_valid, error_message). error_message is empty if valid.
    """
    if not email or not email.strip():
        return False, "Email address is required"

    stripped = email.strip()

    if not re.match(EMAIL_PATTERN, stripped):
        return False, "Please enter a valid email address"

    return True, ""


def validate_file_metadata(content_type: str, size: int) -> Tuple[bool, str]:
    """
    Validate file upload metadata.

    Rules:
    - Content type must be one of: image/png, image/jpeg, application/pdf
    - File size must be ≤ 5MB (5,242,880 bytes)

    Args:
        content_type: The MIME type of the file.
        size: The file size in bytes.

    Returns:
        Tuple of (is_valid, error_message). error_message is empty if valid.
    """
    if not content_type:
        return False, "File type is required"

    if content_type not in ALLOWED_FILE_TYPES:
        return False, f"File type must be one of: {', '.join(ALLOWED_FILE_TYPES)}"

    if size <= 0:
        return False, "File size must be greater than 0"

    if size > MAX_FILE_SIZE_BYTES:
        return False, f"File size must not exceed 5MB ({MAX_FILE_SIZE_BYTES} bytes)"

    return True, ""


def validate_form(form_data: dict) -> Tuple[bool, dict]:
    """
    Validate the entire registration form data dictionary.

    Checks:
    - All mandatory fields are present and non-empty after trimming
    - Full name passes character and length validation
    - Date of birth is a valid calendar date
    - Email is in valid format
    - Phone number is valid for the given country code

    Args:
        form_data: Dictionary containing all form field values.

    Returns:
        Tuple of (is_valid, errors_dict). errors_dict maps field names to error messages.
    """
    errors = {}

    # Check mandatory fields are present and non-empty after trim
    for field_name in MANDATORY_FIELDS:
        value = form_data.get(field_name)
        if value is None:
            errors[field_name] = f"{field_name} is required"
        elif isinstance(value, str) and not value.strip():
            errors[field_name] = f"{field_name} must not be empty"
        elif isinstance(value, bool):
            # Boolean fields (consents) — must be True
            if not value:
                errors[field_name] = f"{field_name} must be accepted"

    # Validate full name (only if present and non-empty)
    full_name = form_data.get("fullName", "")
    if full_name and full_name.strip():
        is_valid, error = validate_full_name(full_name)
        if not is_valid:
            errors["fullName"] = error

    # Validate date of birth
    dob_string = form_data.get("dateOfBirth", "")
    if dob_string and dob_string.strip():
        is_valid, error = validate_dob(dob_string)
        if not is_valid:
            errors["dateOfBirth"] = error

    # Validate email
    email = form_data.get("email", "")
    if email and email.strip():
        is_valid, error = validate_email(email)
        if not is_valid:
            errors["email"] = error

    # Validate phone
    country_code = form_data.get("countryCode", "")
    contact_number = form_data.get("contactNumber", "")
    if contact_number and contact_number.strip():
        is_valid, error = validate_phone(country_code, contact_number)
        if not is_valid:
            errors["contactNumber"] = error

    is_valid = len(errors) == 0
    return is_valid, errors


def sanitize_input(text: str) -> str:
    """
    Sanitize user-submitted text to prevent injection attacks.

    Strips:
    - Script tags and their contents
    - NoSQL injection operators ($gt, $gte, $lt, $lte, $ne, $in, $nin, $where, $regex)
    - HTML event handlers (onclick, onload, onerror, etc.)

    Preserves the semantic text content of the original input.

    Args:
        text: The user-submitted text string.

    Returns:
        The sanitized string with dangerous patterns removed.
    """
    if not text:
        return text

    result = text

    # Remove script tags and their contents (case-insensitive, handles multiline)
    result = re.sub(SANITIZE_SCRIPT_TAG_PATTERN, "", result, flags=re.IGNORECASE | re.DOTALL)

    # Remove HTML event handlers (onclick=, onload=, onerror=, etc.)
    result = re.sub(SANITIZE_HTML_EVENT_PATTERN, "", result, flags=re.IGNORECASE)

    # Remove NoSQL injection operators
    for operator in SANITIZE_NOSQL_OPERATORS:
        result = result.replace(operator, "")

    return result
