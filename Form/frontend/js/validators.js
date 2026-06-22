/**
 * Box Premier League - Client-Side Form Validation
 *
 * Mirrors backend validation rules defined in backend/shared/validators.py
 * and backend/shared/constants.py.
 */

(function () {
  'use strict';

  // ─── Constants ────────────────────────────────────────────────────────────────

  const DOB_CUTOFF = new Date(1992, 0, 1); // 1 Jan 1992 in local time
  const ALLOWED_FILE_TYPES = ['image/png', 'image/jpeg', 'application/pdf'];
  const MAX_FILE_SIZE = 5242880; // 5MB
  const FULL_NAME_MAX_LENGTH = 100;
  const NAME_PATTERN = /^[a-zA-Z\s.\-']+$/;
  const EMAIL_PATTERN = /^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$/;
  const INDIA_PHONE_DIGITS = 10;
  const PHONE_MIN_DIGITS = 7;
  const PHONE_MAX_DIGITS = 15;

  // Fields that are mandatory (text/select inputs validated as non-empty after trim)
  const MANDATORY_TEXT_FIELDS = [
    'center',
    'fullName',
    'dateOfBirth',
    'contactNumber',
    'email',
    'tShirtSize',
    'tShirtNumber',
  ];

  // Radio groups that must have a selection
  const MANDATORY_RADIO_GROUPS = ['playingRole', 'battingStyle', 'bowlingStyle'];

  // File upload fields that are required
  const MANDATORY_FILE_FIELDS = ['dobProof', 'recentPhoto', 'addressProof'];

  // Consent checkboxes that must be checked
  const MANDATORY_CONSENTS = ['gradingConsent', 'termsConsent'];

  // ─── Validation Functions ─────────────────────────────────────────────────────

  /**
   * Validate full name: 1-100 chars, allowed character set only.
   * @param {string} name
   * @returns {{valid: boolean, message: string}}
   */
  function validateFullName(name) {
    const trimmed = (name || '').trim();
    if (trimmed.length === 0) {
      return { valid: false, message: 'Full name is required.' };
    }
    if (trimmed.length > FULL_NAME_MAX_LENGTH) {
      return { valid: false, message: 'Full name must not exceed 100 characters.' };
    }
    if (!NAME_PATTERN.test(trimmed)) {
      return {
        valid: false,
        message: 'Full name may only contain letters, spaces, periods, hyphens, and apostrophes.',
      };
    }
    return { valid: true, message: '' };
  }

  /**
   * Check if a date string represents a valid calendar date.
   * @param {string} dateStr - Date in YYYY-MM-DD format
   * @returns {boolean}
   */
  function isValidCalendarDate(dateStr) {
    if (!dateStr) return false;
    const parts = dateStr.split('-');
    if (parts.length !== 3) return false;
    const year = parseInt(parts[0], 10);
    const month = parseInt(parts[1], 10);
    const day = parseInt(parts[2], 10);
    if (isNaN(year) || isNaN(month) || isNaN(day)) return false;
    if (month < 1 || month > 12) return false;
    if (day < 1 || day > 31) return false;
    // Use Date constructor to verify date validity (handles leap years, month lengths)
    const d = new Date(year, month - 1, day);
    return d.getFullYear() === year && d.getMonth() === month - 1 && d.getDate() === day;
  }

  /**
   * Validate date of birth: must be a valid calendar date.
   * @param {string} dateStr
   * @returns {{valid: boolean, message: string}}
   */
  function validateDateOfBirth(dateStr) {
    const trimmed = (dateStr || '').trim();
    if (trimmed.length === 0) {
      return { valid: false, message: 'Date of birth is required.' };
    }
    if (!isValidCalendarDate(trimmed)) {
      return { valid: false, message: 'Please enter a valid calendar date.' };
    }
    return { valid: true, message: '' };
  }

  /**
   * Check DOB eligibility: must be on or before 1 Jan 1992.
   * @param {string} dateStr - YYYY-MM-DD
   * @returns {boolean} true if eligible
   */
  function checkEligibility(dateStr) {
    if (!isValidCalendarDate(dateStr)) return false;
    var parts = dateStr.split('-');
    var dob = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10));
    return dob <= DOB_CUTOFF;
  }

  /**
   * Calculate age in full years from DOB to a reference date.
   * @param {string} dobStr - YYYY-MM-DD
   * @param {Date} [referenceDate] - Defaults to today
   * @returns {number|null} Age in full years or null if invalid
   */
  function calculateAge(dobStr, referenceDate) {
    if (!isValidCalendarDate(dobStr)) return null;
    var ref = referenceDate || new Date();
    var parts = dobStr.split('-');
    var birthYear = parseInt(parts[0], 10);
    var birthMonth = parseInt(parts[1], 10) - 1;
    var birthDay = parseInt(parts[2], 10);

    var age = ref.getFullYear() - birthYear;
    var monthDiff = ref.getMonth() - birthMonth;
    if (monthDiff < 0 || (monthDiff === 0 && ref.getDate() < birthDay)) {
      age--;
    }
    return age;
  }

  /**
   * Validate contact number based on country code.
   * India (+91): exactly 10 digits
   * International: 7-15 digits
   * @param {string} countryCode
   * @param {string} number
   * @returns {{valid: boolean, message: string}}
   */
  function validateContactNumber(countryCode, number) {
    var trimmed = (number || '').trim();
    if (trimmed.length === 0) {
      return { valid: false, message: 'Contact number is required.' };
    }
    // Must contain only digits
    if (!/^\d+$/.test(trimmed)) {
      return { valid: false, message: 'Contact number must contain only digits.' };
    }
    if (countryCode === '+91') {
      if (trimmed.length !== INDIA_PHONE_DIGITS) {
        return { valid: false, message: 'Indian phone number must be exactly 10 digits.' };
      }
    } else {
      if (trimmed.length < PHONE_MIN_DIGITS || trimmed.length > PHONE_MAX_DIGITS) {
        return { valid: false, message: 'Phone number must be between 7 and 15 digits.' };
      }
    }
    return { valid: true, message: '' };
  }

  /**
   * Validate email address.
   * @param {string} email
   * @returns {{valid: boolean, message: string}}
   */
  function validateEmail(email) {
    var trimmed = (email || '').trim();
    if (trimmed.length === 0) {
      return { valid: false, message: 'Email address is required.' };
    }
    if (!EMAIL_PATTERN.test(trimmed)) {
      return { valid: false, message: 'Please enter a valid email address.' };
    }
    return { valid: true, message: '' };
  }

  /**
   * Validate a file upload (type and size).
   * @param {File|null} file
   * @returns {{valid: boolean, message: string}}
   */
  function validateFile(file) {
    if (!file) {
      return { valid: false, message: 'This file upload is required.' };
    }
    if (ALLOWED_FILE_TYPES.indexOf(file.type) === -1) {
      return { valid: false, message: 'Accepted formats: PNG, JPEG, PDF only.' };
    }
    if (file.size > MAX_FILE_SIZE) {
      return { valid: false, message: 'File size must not exceed 5MB.' };
    }
    return { valid: true, message: '' };
  }

  /**
   * Validate a required text/select field is non-empty after trim.
   * @param {string} value
   * @param {string} fieldLabel
   * @returns {{valid: boolean, message: string}}
   */
  function validateRequired(value, fieldLabel) {
    var trimmed = (value || '').trim();
    if (trimmed.length === 0) {
      return { valid: false, message: (fieldLabel || 'This field') + ' is required.' };
    }
    return { valid: true, message: '' };
  }

  /**
   * Validate that a radio group has a selection.
   * @param {string} groupName
   * @returns {{valid: boolean, message: string}}
   */
  function validateRadioGroup(groupName) {
    var radios = document.querySelectorAll('input[name="' + groupName + '"]');
    var selected = false;
    for (var i = 0; i < radios.length; i++) {
      if (radios[i].checked) {
        selected = true;
        break;
      }
    }
    if (!selected) {
      return { valid: false, message: 'Please select an option.' };
    }
    return { valid: true, message: '' };
  }

  // ─── UI Helpers ───────────────────────────────────────────────────────────────

  /**
   * Show an error message for a field and add the 'error' class.
   * @param {string} fieldId
   * @param {string} message
   */
  function showError(fieldId, message) {
    var errorDiv = document.getElementById(fieldId + '-error');
    var field = document.getElementById(fieldId);
    if (errorDiv) {
      errorDiv.textContent = message;
    }
    if (field) {
      field.classList.add('error');
    }
  }

  /**
   * Clear the error message and remove the 'error' class for a field.
   * @param {string} fieldId
   */
  function clearError(fieldId) {
    var errorDiv = document.getElementById(fieldId + '-error');
    var field = document.getElementById(fieldId);
    if (errorDiv) {
      errorDiv.textContent = '';
    }
    if (field) {
      field.classList.remove('error');
    }
  }

  /**
   * Show an error for a radio group (fieldset-based).
   * @param {string} groupName
   * @param {string} message
   */
  function showRadioError(groupName, message) {
    var errorDiv = document.getElementById(groupName + '-error');
    if (errorDiv) {
      errorDiv.textContent = message;
    }
    // Add error class to the radio group container
    var radios = document.querySelectorAll('input[name="' + groupName + '"]');
    if (radios.length > 0) {
      var container = radios[0].closest('.radio-group');
      if (container) {
        container.classList.add('error');
      }
    }
  }

  /**
   * Clear error for a radio group.
   * @param {string} groupName
   */
  function clearRadioError(groupName) {
    var errorDiv = document.getElementById(groupName + '-error');
    if (errorDiv) {
      errorDiv.textContent = '';
    }
    var radios = document.querySelectorAll('input[name="' + groupName + '"]');
    if (radios.length > 0) {
      var container = radios[0].closest('.radio-group');
      if (container) {
        container.classList.remove('error');
      }
    }
  }

  /**
   * Scroll to the first element with an error.
   */
  function scrollToFirstError() {
    var firstError =
      document.querySelector('.error-message:not(:empty)') ||
      document.querySelector('.error');
    if (firstError) {
      firstError.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  // ─── Field-Level Validation (called on blur) ──────────────────────────────────

  /**
   * Validate a single field by its ID, display errors.
   * @param {string} fieldId
   * @returns {boolean} true if valid
   */
  function validateField(fieldId) {
    var result;
    switch (fieldId) {
      case 'center':
        result = validateRequired(document.getElementById('center').value, 'Center');
        break;

      case 'fullName':
        result = validateFullName(document.getElementById('fullName').value);
        break;

      case 'dateOfBirth':
        result = validateDateOfBirth(document.getElementById('dateOfBirth').value);
        if (result.valid) {
          var dobVal = document.getElementById('dateOfBirth').value;
          if (!checkEligibility(dobVal)) {
            result = { valid: false, message: 'You are not eligible (DOB must be on or before 1 Jan 1992).' };
          }
        }
        break;

      case 'contactNumber':
        var countryCodeEl = document.getElementById('countryCode');
        var countryCode = countryCodeEl ? countryCodeEl.value : '+91';
        result = validateContactNumber(countryCode, document.getElementById('contactNumber').value);
        break;

      case 'email':
        result = validateEmail(document.getElementById('email').value);
        break;

      case 'dobProof':
      case 'recentPhoto':
      case 'addressProof':
        var fileInput = document.getElementById(fieldId);
        var file = fileInput && fileInput.files ? fileInput.files[0] : null;
        result = validateFile(file);
        break;

      case 'tShirtSize':
        result = validateRequired(document.getElementById('tShirtSize').value, 'T-Shirt size');
        break;

      case 'tShirtNumber':
        result = validateRequired(document.getElementById('tShirtNumber').value, 'T-Shirt number');
        break;

      case 'gradingConsent':
        var gc = document.getElementById('gradingConsent');
        result = gc && gc.checked
          ? { valid: true, message: '' }
          : { valid: false, message: 'You must agree to the grading session consent.' };
        break;

      case 'termsConsent':
        var tc = document.getElementById('termsConsent');
        result = tc && tc.checked
          ? { valid: true, message: '' }
          : { valid: false, message: 'You must agree to the Terms & Conditions.' };
        break;

      default:
        result = { valid: true, message: '' };
    }

    if (result.valid) {
      clearError(fieldId);
    } else {
      showError(fieldId, result.message);
    }

    return result.valid;
  }

  /**
   * Validate a radio group by name, display errors.
   * @param {string} groupName
   * @returns {boolean}
   */
  function validateRadioField(groupName) {
    var result = validateRadioGroup(groupName);
    if (result.valid) {
      clearRadioError(groupName);
    } else {
      showRadioError(groupName, result.message);
    }
    return result.valid;
  }

  // ─── Full Form Validation ─────────────────────────────────────────────────────

  /**
   * Run validation on the entire form. Returns true if all fields are valid.
   * @returns {boolean}
   */
  function validateAllFields() {
    var allValid = true;

    // Text/select fields
    for (var i = 0; i < MANDATORY_TEXT_FIELDS.length; i++) {
      if (!validateField(MANDATORY_TEXT_FIELDS[i])) {
        allValid = false;
      }
    }

    // Radio groups
    for (var j = 0; j < MANDATORY_RADIO_GROUPS.length; j++) {
      if (!validateRadioField(MANDATORY_RADIO_GROUPS[j])) {
        allValid = false;
      }
    }

    // File uploads
    for (var k = 0; k < MANDATORY_FILE_FIELDS.length; k++) {
      if (!validateField(MANDATORY_FILE_FIELDS[k])) {
        allValid = false;
      }
    }

    // Consents
    for (var m = 0; m < MANDATORY_CONSENTS.length; m++) {
      if (!validateField(MANDATORY_CONSENTS[m])) {
        allValid = false;
      }
    }

    return allValid;
  }

  // ─── Payment Button State Management ──────────────────────────────────────────

  /**
   * Update the payment button disabled state based on consents and form validity.
   * The button is enabled only when both consents are checked AND all validations pass.
   */
  function updatePaymentButtonState() {
    var payBtn = document.getElementById('proceedToPay');
    var consentWarning = document.getElementById('consent-warning');
    var gradingConsent = document.getElementById('gradingConsent');
    var termsConsent = document.getElementById('termsConsent');

    if (!payBtn) return;

    var bothConsents = gradingConsent && gradingConsent.checked && termsConsent && termsConsent.checked;

    // Show/hide consent warning
    if (consentWarning) {
      consentWarning.style.display = bothConsents ? 'none' : 'block';
    }

    if (!bothConsents) {
      payBtn.disabled = true;
      return;
    }

    // Check all fields silently (don't display errors here, just check state)
    var formIsValid = isFormValidSilent();
    payBtn.disabled = !formIsValid;
  }

  /**
   * Silently check if the form is valid without displaying errors.
   * Used to determine payment button state without triggering error display.
   * @returns {boolean}
   */
  function isFormValidSilent() {
    // Text/select fields
    for (var i = 0; i < MANDATORY_TEXT_FIELDS.length; i++) {
      var fieldId = MANDATORY_TEXT_FIELDS[i];
      var el = document.getElementById(fieldId);
      if (!el) return false;
      var val = (el.value || '').trim();
      if (val.length === 0) return false;
    }

    // Additional validations for specific fields
    var nameResult = validateFullName(document.getElementById('fullName').value);
    if (!nameResult.valid) return false;

    var dobEl = document.getElementById('dateOfBirth');
    if (dobEl) {
      var dobResult = validateDateOfBirth(dobEl.value);
      if (!dobResult.valid) return false;
      if (!checkEligibility(dobEl.value)) return false;
    }

    var countryCodeEl = document.getElementById('countryCode');
    var cc = countryCodeEl ? countryCodeEl.value : '+91';
    var phoneResult = validateContactNumber(cc, document.getElementById('contactNumber').value);
    if (!phoneResult.valid) return false;

    var emailResult = validateEmail(document.getElementById('email').value);
    if (!emailResult.valid) return false;

    // Radio groups
    for (var j = 0; j < MANDATORY_RADIO_GROUPS.length; j++) {
      var result = validateRadioGroup(MANDATORY_RADIO_GROUPS[j]);
      if (!result.valid) return false;
    }

    // File uploads
    for (var k = 0; k < MANDATORY_FILE_FIELDS.length; k++) {
      var fileInput = document.getElementById(MANDATORY_FILE_FIELDS[k]);
      var file = fileInput && fileInput.files ? fileInput.files[0] : null;
      var fileResult = validateFile(file);
      if (!fileResult.valid) return false;
    }

    // Consents
    var gc = document.getElementById('gradingConsent');
    var tc = document.getElementById('termsConsent');
    if (!gc || !gc.checked) return false;
    if (!tc || !tc.checked) return false;

    return true;
  }

  // ─── DOB Change Handler (Age auto-calc + Eligibility) ─────────────────────────

  // IDs of all fields that appear below DOB in the form (to disable when ineligible)
  var FIELDS_BELOW_DOB = [
    'dobProof',
    'countryCode',
    'contactNumber',
    'notIndianNumber',
    'email',
    'recentPhoto',
    'addressProof',
    'role-batter', 'role-bowler', 'role-allrounder', 'role-wicketkeeper',
    'bat-right', 'bat-left',
    'bowl-rap', 'bowl-lap', 'bowl-ras', 'bowl-las', 'bowl-rhs', 'bowl-lhs', 'bowl-na', 'bowl-all',
    'previousExperience',
    'gradingConsent',
    'tShirtSize',
    'tShirtNumber',
    'termsConsent'
  ];

  /**
   * Disable all form fields below the DOB section and the payment button.
   */
  function disableFieldsBelowDOB() {
    for (var i = 0; i < FIELDS_BELOW_DOB.length; i++) {
      var el = document.getElementById(FIELDS_BELOW_DOB[i]);
      if (el) el.disabled = true;
    }
    var payBtn = document.getElementById('proceedToPay');
    if (payBtn) payBtn.disabled = true;
  }

  /**
   * Enable all form fields below the DOB section.
   * Respects the country code lock state (disabled unless "Not an Indian number" is checked).
   */
  function enableFieldsBelowDOB() {
    for (var i = 0; i < FIELDS_BELOW_DOB.length; i++) {
      var el = document.getElementById(FIELDS_BELOW_DOB[i]);
      if (el) el.disabled = false;
    }
    // Re-lock country code if "Not an Indian number" is unchecked
    var notIndianCheckbox = document.getElementById('notIndianNumber');
    var countryCodeSelect = document.getElementById('countryCode');
    if (notIndianCheckbox && countryCodeSelect && !notIndianCheckbox.checked) {
      countryCodeSelect.disabled = true;
    }
  }

  /**
   * Handle DOB field change: auto-calculate age and check eligibility.
   * If DOB is after 1 Jan 1992: show banner, disable all subsequent fields and payment.
   * If DOB is on or before 1 Jan 1992: hide banner, enable subsequent fields.
   */
  function handleDOBChange() {
    var dobEl = document.getElementById('dateOfBirth');
    var ageEl = document.getElementById('age');
    var banner = document.getElementById('eligibility-banner');

    if (!dobEl) return;

    var dobVal = dobEl.value;
    clearError('dateOfBirth');

    if (!dobVal || !isValidCalendarDate(dobVal)) {
      if (ageEl) ageEl.value = '';
      if (banner) banner.hidden = true;
      enableFieldsBelowDOB();
      updatePaymentButtonState();
      return;
    }

    // Calculate and display age
    var age = calculateAge(dobVal);
    if (ageEl) {
      ageEl.value = age !== null ? age : '';
    }

    // Eligibility check
    var eligible = checkEligibility(dobVal);
    if (banner) {
      banner.hidden = eligible;
    }

    if (!eligible) {
      // DOB is AFTER 1 January 1992 — not eligible
      showError('dateOfBirth', 'You are not eligible (DOB must be on or before 1 Jan 1992).');
      disableFieldsBelowDOB();
    } else {
      // DOB is on or before 1 January 1992 — eligible
      enableFieldsBelowDOB();
    }

    updatePaymentButtonState();
  }

  // ─── Country Code Toggle Handler ─────────────────────────────────────────────

  /**
   * Handle "Not an Indian number" checkbox change.
   */
  function handleNotIndianToggle() {
    var checkbox = document.getElementById('notIndianNumber');
    var countryCodeSelect = document.getElementById('countryCode');

    if (!checkbox || !countryCodeSelect) return;

    if (checkbox.checked) {
      countryCodeSelect.disabled = false;
    } else {
      countryCodeSelect.value = '+91';
      countryCodeSelect.disabled = true;
    }

    // Re-validate phone when country code context changes
    validateField('contactNumber');
    updatePaymentButtonState();
  }

  // ─── Event Binding ────────────────────────────────────────────────────────────

  /**
   * Initialize all validation event listeners.
   */
  function initValidation() {
    // Blur listeners for text/select fields
    var blurFields = ['center', 'fullName', 'dateOfBirth', 'contactNumber', 'email', 'tShirtSize', 'tShirtNumber'];
    blurFields.forEach(function (fieldId) {
      var el = document.getElementById(fieldId);
      if (el) {
        el.addEventListener('blur', function () {
          validateField(fieldId);
          updatePaymentButtonState();
        });
        // Also listen on input/change for real-time button state updates
        el.addEventListener('input', function () {
          updatePaymentButtonState();
        });
        el.addEventListener('change', function () {
          validateField(fieldId);
          updatePaymentButtonState();
        });
      }
    });

    // DOB special handler
    var dobEl = document.getElementById('dateOfBirth');
    if (dobEl) {
      dobEl.addEventListener('change', handleDOBChange);
      dobEl.addEventListener('input', handleDOBChange);
    }

    // File upload change listeners
    MANDATORY_FILE_FIELDS.forEach(function (fieldId) {
      var el = document.getElementById(fieldId);
      if (el) {
        el.addEventListener('change', function () {
          validateField(fieldId);
          updatePaymentButtonState();
        });
      }
    });

    // Radio group change listeners
    MANDATORY_RADIO_GROUPS.forEach(function (groupName) {
      var radios = document.querySelectorAll('input[name="' + groupName + '"]');
      radios.forEach(function (radio) {
        radio.addEventListener('change', function () {
          validateRadioField(groupName);
          updatePaymentButtonState();
        });
      });
    });

    // Consent checkboxes
    MANDATORY_CONSENTS.forEach(function (fieldId) {
      var el = document.getElementById(fieldId);
      if (el) {
        el.addEventListener('change', function () {
          validateField(fieldId);
          updatePaymentButtonState();
        });
      }
    });

    // "Not an Indian number" toggle
    var notIndianCheckbox = document.getElementById('notIndianNumber');
    if (notIndianCheckbox) {
      notIndianCheckbox.addEventListener('change', handleNotIndianToggle);
    }

    // Country code change re-validates phone
    var countryCodeSelect = document.getElementById('countryCode');
    if (countryCodeSelect) {
      countryCodeSelect.addEventListener('change', function () {
        validateField('contactNumber');
        updatePaymentButtonState();
      });
    }

    // Payment button click: full validate + scroll to first error
    var payBtn = document.getElementById('proceedToPay');
    if (payBtn) {
      payBtn.addEventListener('click', function (e) {
        var allValid = validateAllFields();
        if (!allValid) {
          e.preventDefault();
          e.stopPropagation();
          scrollToFirstError();
          return false;
        }
        // If valid, proceed (payment.js handles the rest)
      });
    }

    // Initial state
    updatePaymentButtonState();
  }

  // ─── Initialize on DOM Ready ──────────────────────────────────────────────────

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initValidation);
  } else {
    initValidation();
  }

  // ─── Export for testing and other modules ─────────────────────────────────────

  window.BPLValidators = {
    validateFullName: validateFullName,
    validateDateOfBirth: validateDateOfBirth,
    checkEligibility: checkEligibility,
    calculateAge: calculateAge,
    validateContactNumber: validateContactNumber,
    validateEmail: validateEmail,
    validateFile: validateFile,
    validateRequired: validateRequired,
    validateRadioGroup: validateRadioGroup,
    validateField: validateField,
    validateRadioField: validateRadioField,
    validateAllFields: validateAllFields,
    updatePaymentButtonState: updatePaymentButtonState,
    scrollToFirstError: scrollToFirstError,
    isValidCalendarDate: isValidCalendarDate,
    isFormValidSilent: isFormValidSilent,
    // Constants exposed for testing
    DOB_CUTOFF: DOB_CUTOFF,
    ALLOWED_FILE_TYPES: ALLOWED_FILE_TYPES,
    MAX_FILE_SIZE: MAX_FILE_SIZE,
    FULL_NAME_MAX_LENGTH: FULL_NAME_MAX_LENGTH,
    NAME_PATTERN: NAME_PATTERN,
    EMAIL_PATTERN: EMAIL_PATTERN,
  };
})();
