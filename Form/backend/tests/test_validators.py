"""
Unit tests for the input validation module.

Tests cover all validation functions: full name, DOB, eligibility,
age calculation, phone, email, file metadata, form validation, and sanitization.
"""

import pytest
from datetime import date

from backend.shared.validators import (
    validate_full_name,
    validate_dob,
    check_eligibility,
    calculate_age,
    validate_phone,
    validate_email,
    validate_file_metadata,
    validate_form,
    sanitize_input,
)


class TestValidateFullName:
    """Tests for validate_full_name function."""

    def test_valid_simple_name(self):
        is_valid, error = validate_full_name("John Smith")
        assert is_valid is True
        assert error == ""

    def test_valid_name_with_period(self):
        is_valid, error = validate_full_name("Dr. John Smith")
        assert is_valid is True
        assert error == ""

    def test_valid_name_with_hyphen(self):
        is_valid, error = validate_full_name("Mary-Jane Watson")
        assert is_valid is True
        assert error == ""

    def test_valid_name_with_apostrophe(self):
        is_valid, error = validate_full_name("O'Brien")
        assert is_valid is True
        assert error == ""

    def test_valid_single_character(self):
        is_valid, error = validate_full_name("A")
        assert is_valid is True
        assert error == ""

    def test_valid_100_characters(self):
        name = "A" * 100
        is_valid, error = validate_full_name(name)
        assert is_valid is True
        assert error == ""

    def test_invalid_empty_string(self):
        is_valid, error = validate_full_name("")
        assert is_valid is False
        assert "required" in error.lower()

    def test_invalid_whitespace_only(self):
        is_valid, error = validate_full_name("   ")
        assert is_valid is False
        assert "required" in error.lower()

    def test_invalid_exceeds_100_chars(self):
        name = "A" * 101
        is_valid, error = validate_full_name(name)
        assert is_valid is False
        assert "100" in error

    def test_invalid_contains_digit(self):
        is_valid, error = validate_full_name("John123")
        assert is_valid is False
        assert "alphabetic" in error.lower()

    def test_invalid_contains_special_char(self):
        is_valid, error = validate_full_name("John@Smith")
        assert is_valid is False

    def test_strips_whitespace_before_validation(self):
        is_valid, error = validate_full_name("  John Smith  ")
        assert is_valid is True
        assert error == ""


class TestValidateDob:
    """Tests for validate_dob function."""

    def test_valid_date(self):
        is_valid, error = validate_dob("1985-06-15")
        assert is_valid is True
        assert error == ""

    def test_valid_leap_year(self):
        is_valid, error = validate_dob("2000-02-29")
        assert is_valid is True
        assert error == ""

    def test_invalid_feb_29_non_leap(self):
        is_valid, error = validate_dob("2001-02-29")
        assert is_valid is False

    def test_invalid_month_13(self):
        is_valid, error = validate_dob("1990-13-01")
        assert is_valid is False

    def test_invalid_day_32(self):
        is_valid, error = validate_dob("1990-01-32")
        assert is_valid is False

    def test_invalid_empty_string(self):
        is_valid, error = validate_dob("")
        assert is_valid is False

    def test_invalid_format(self):
        is_valid, error = validate_dob("15/06/1985")
        assert is_valid is False

    def test_invalid_not_a_date(self):
        is_valid, error = validate_dob("not-a-date")
        assert is_valid is False


class TestCheckEligibility:
    """Tests for check_eligibility function."""

    def test_eligible_date_before_cutoff(self):
        assert check_eligibility(date(1980, 5, 10)) is True

    def test_eligible_exact_cutoff(self):
        assert check_eligibility(date(1992, 1, 1)) is True

    def test_ineligible_day_after_cutoff(self):
        assert check_eligibility(date(1992, 1, 2)) is False

    def test_ineligible_year_after_cutoff(self):
        assert check_eligibility(date(2000, 6, 15)) is False


class TestCalculateAge:
    """Tests for calculate_age function."""

    def test_age_on_birthday(self):
        dob = date(1990, 6, 15)
        reference = date(2024, 6, 15)
        assert calculate_age(dob, reference) == 34

    def test_age_before_birthday(self):
        dob = date(1990, 6, 15)
        reference = date(2024, 6, 14)
        assert calculate_age(dob, reference) == 33

    def test_age_after_birthday(self):
        dob = date(1990, 6, 15)
        reference = date(2024, 6, 16)
        assert calculate_age(dob, reference) == 34

    def test_age_same_year(self):
        dob = date(2024, 1, 1)
        reference = date(2024, 12, 31)
        assert calculate_age(dob, reference) == 0

    def test_age_leap_year_birthday(self):
        dob = date(2000, 2, 29)
        reference = date(2024, 2, 28)
        assert calculate_age(dob, reference) == 23

    def test_age_leap_year_birthday_on_leap_year(self):
        dob = date(2000, 2, 29)
        reference = date(2024, 2, 29)
        assert calculate_age(dob, reference) == 24


class TestValidatePhone:
    """Tests for validate_phone function."""

    def test_valid_india_10_digits(self):
        is_valid, error = validate_phone("+91", "9876543210")
        assert is_valid is True
        assert error == ""

    def test_invalid_india_9_digits(self):
        is_valid, error = validate_phone("+91", "987654321")
        assert is_valid is False
        assert "10" in error

    def test_invalid_india_11_digits(self):
        is_valid, error = validate_phone("+91", "98765432100")
        assert is_valid is False

    def test_valid_international_7_digits(self):
        is_valid, error = validate_phone("+1", "1234567")
        assert is_valid is True
        assert error == ""

    def test_valid_international_15_digits(self):
        is_valid, error = validate_phone("+44", "123456789012345")
        assert is_valid is True
        assert error == ""

    def test_invalid_international_6_digits(self):
        is_valid, error = validate_phone("+1", "123456")
        assert is_valid is False

    def test_invalid_international_16_digits(self):
        is_valid, error = validate_phone("+44", "1234567890123456")
        assert is_valid is False

    def test_invalid_non_digits(self):
        is_valid, error = validate_phone("+91", "98765abc10")
        assert is_valid is False
        assert "digits" in error.lower()

    def test_invalid_empty_number(self):
        is_valid, error = validate_phone("+91", "")
        assert is_valid is False

    def test_invalid_empty_country_code(self):
        is_valid, error = validate_phone("", "9876543210")
        assert is_valid is False


class TestValidateEmail:
    """Tests for validate_email function."""

    def test_valid_email(self):
        is_valid, error = validate_email("user@example.com")
        assert is_valid is True
        assert error == ""

    def test_valid_email_with_dots(self):
        is_valid, error = validate_email("first.last@example.co.uk")
        assert is_valid is True
        assert error == ""

    def test_valid_email_with_plus(self):
        is_valid, error = validate_email("user+tag@example.com")
        assert is_valid is True
        assert error == ""

    def test_invalid_no_at(self):
        is_valid, error = validate_email("userexample.com")
        assert is_valid is False

    def test_invalid_no_domain_dot(self):
        is_valid, error = validate_email("user@example")
        assert is_valid is False

    def test_invalid_empty(self):
        is_valid, error = validate_email("")
        assert is_valid is False

    def test_invalid_multiple_at(self):
        is_valid, error = validate_email("user@@example.com")
        assert is_valid is False


class TestValidateFileMetadata:
    """Tests for validate_file_metadata function."""

    def test_valid_png_small(self):
        is_valid, error = validate_file_metadata("image/png", 1024)
        assert is_valid is True
        assert error == ""

    def test_valid_jpeg_max_size(self):
        is_valid, error = validate_file_metadata("image/jpeg", 5_242_880)
        assert is_valid is True
        assert error == ""

    def test_valid_pdf(self):
        is_valid, error = validate_file_metadata("application/pdf", 2_000_000)
        assert is_valid is True
        assert error == ""

    def test_invalid_type(self):
        is_valid, error = validate_file_metadata("image/gif", 1024)
        assert is_valid is False
        assert "type" in error.lower()

    def test_invalid_size_exceeds_5mb(self):
        is_valid, error = validate_file_metadata("image/png", 5_242_881)
        assert is_valid is False
        assert "5MB" in error

    def test_invalid_zero_size(self):
        is_valid, error = validate_file_metadata("image/png", 0)
        assert is_valid is False

    def test_invalid_empty_type(self):
        is_valid, error = validate_file_metadata("", 1024)
        assert is_valid is False


class TestValidateForm:
    """Tests for validate_form function."""

    def _valid_form_data(self):
        """Helper to produce a valid form data dict."""
        return {
            "center": "Center 1",
            "fullName": "John Smith",
            "dateOfBirth": "1985-06-15",
            "contactNumber": "9876543210",
            "countryCode": "+91",
            "email": "john@example.com",
            "playingRole": "Batter",
            "battingStyle": "Right-Handed",
            "bowlingStyle": "Right Arm Pace",
            "tShirtSize": "L",
            "tShirtNumber": 7,
            "gradingConsent": True,
            "termsConsent": True,
        }

    def test_valid_form(self):
        is_valid, errors = validate_form(self._valid_form_data())
        assert is_valid is True
        assert errors == {}

    def test_missing_mandatory_field(self):
        data = self._valid_form_data()
        del data["fullName"]
        is_valid, errors = validate_form(data)
        assert is_valid is False
        assert "fullName" in errors

    def test_empty_mandatory_field(self):
        data = self._valid_form_data()
        data["email"] = "   "
        is_valid, errors = validate_form(data)
        assert is_valid is False
        assert "email" in errors

    def test_invalid_email_format(self):
        data = self._valid_form_data()
        data["email"] = "not-an-email"
        is_valid, errors = validate_form(data)
        assert is_valid is False
        assert "email" in errors

    def test_invalid_full_name(self):
        data = self._valid_form_data()
        data["fullName"] = "John123"
        is_valid, errors = validate_form(data)
        assert is_valid is False
        assert "fullName" in errors

    def test_consent_not_accepted(self):
        data = self._valid_form_data()
        data["gradingConsent"] = False
        is_valid, errors = validate_form(data)
        assert is_valid is False
        assert "gradingConsent" in errors


class TestSanitizeInput:
    """Tests for sanitize_input function."""

    def test_removes_script_tags(self):
        result = sanitize_input("Hello <script>alert('xss')</script> World")
        assert "<script" not in result
        assert "alert" not in result
        assert "Hello" in result
        assert "World" in result

    def test_removes_script_tags_case_insensitive(self):
        result = sanitize_input("<SCRIPT>alert('xss')</SCRIPT>")
        assert "<SCRIPT" not in result.upper() or "alert" not in result

    def test_removes_nosql_operators(self):
        result = sanitize_input("value $gt 100")
        assert "$gt" not in result
        assert "value" in result
        assert "100" in result

    def test_removes_where_operator(self):
        result = sanitize_input("query $where something")
        assert "$where" not in result

    def test_removes_html_event_handlers(self):
        result = sanitize_input('text onclick="hack()" more')
        assert "onclick" not in result
        assert "text" in result
        assert "more" in result

    def test_removes_onload_handler(self):
        result = sanitize_input('<img onload="steal()" />')
        assert "onload" not in result

    def test_preserves_normal_text(self):
        text = "Hello, my name is John. I play cricket."
        result = sanitize_input(text)
        assert result == text

    def test_empty_string(self):
        result = sanitize_input("")
        assert result == ""

    def test_none_input(self):
        result = sanitize_input(None)
        assert result is None
