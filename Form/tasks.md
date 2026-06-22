# Implementation Plan: Box Premier League Registration

## Overview

This plan implements a serverless player registration system for the Box Premier League cricket tournament (35+ category). The backend uses Python (AWS Lambda), DynamoDB, S3, and SES. The frontend is a static HTML/CSS/JavaScript SPA served from S3 via CloudFront. Payment uses UPI deep links (mobile) and QR codes (desktop) with webhook verification. Property-based tests use the `hypothesis` library (Python).

## Tasks

- [x] 1. Set up project structure and shared utilities
  - [x] 1.1 Create project directory structure and configuration files
    - Create `backend/` directory with `lambdas/`, `shared/`, `tests/` subdirectories
    - Create `frontend/` directory with `index.html`, `css/`, `js/` subdirectories
    - Create `infrastructure/` directory for CloudFormation/SAM template
    - Add `requirements.txt` with boto3, hypothesis, pytest dependencies
    - Add `package.json` for frontend dev tooling (optional linting)
    - _Requirements: 12.1, 12.2, 12.3, 12.4_

  - [x] 1.2 Define shared constants, configuration, and data models
    - Create `backend/shared/config.py` with centers list (16 centers), UPI merchant config, SES config, fee amount, and field constraints
    - Create `backend/shared/models.py` with Python dataclasses for TempSession, Registration, and FormData matching DynamoDB schemas
    - Create `backend/shared/constants.py` with allowed file types, max file size, DOB eligibility cutoff date (1992-01-01), field validation rules
    - _Requirements: 1.2, 2.1, 3.5, 3.6, 7.1_

  - [x] 1.3 Implement input validation module
    - Create `backend/shared/validators.py` with functions: `validate_full_name(name)`, `validate_dob(dob_string)`, `check_eligibility(dob)`, `calculate_age(dob, reference_date)`, `validate_phone(country_code, number)`, `validate_email(email)`, `validate_file_metadata(content_type, size)`, `validate_form(form_data)`, `sanitize_input(text)`
    - Full name: 1-100 chars, only alphabetic + space + period + hyphen + apostrophe
    - DOB eligibility: on or before 1 Jan 1992
    - Age calculation: full years elapsed
    - Phone: valid digit count for country code
    - Email: RFC 5322 pattern (one @, valid domain with dot)
    - File: type in [image/png, image/jpeg, application/pdf], size ≤ 5MB
    - Sanitize: strip script tags, NoSQL operators ($gt, $where), HTML event handlers
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.9, 2.11, 3.5, 3.6, 8.1, 8.2, 8.3, 8.7, 13.7_

  - [ ]* 1.4 Write property tests for DOB eligibility (Property 1)
    - **Property 1: DOB Eligibility Check**
    - Generate random dates across 1920–2010 range using hypothesis
    - Verify eligibility returns True iff date ≤ 1992-01-01
    - Minimum 100 iterations
    - **Validates: Requirements 2.4, 2.5**

  - [ ]* 1.5 Write property tests for age calculation (Property 2)
    - **Property 2: Age Calculation Correctness**
    - Generate random (DOB, reference_date) pairs where DOB < reference_date
    - Verify age equals full years elapsed (birthday-based)
    - Minimum 100 iterations
    - **Validates: Requirements 2.3**

  - [ ]* 1.6 Write property tests for full name validation (Properties 3, 4)
    - **Property 3: Full Name Length Validation**
    - Generate arbitrary-length strings (0–200 chars), verify acceptance threshold at 1–100
    - **Property 4: Full Name Character Set Validation**
    - Generate strings from mixed character sets, verify only allowed chars accepted
    - Minimum 100 iterations each
    - **Validates: Requirements 2.1, 8.2**

  - [ ]* 1.7 Write property tests for phone, email, file, and date validation (Properties 5, 6, 7, 8, 10)
    - **Property 5: Phone Number Validation** — random digit strings with country codes
    - **Property 6: Email Address Validation** — random strings with/without valid email patterns
    - **Property 7: File Type Validation** — random MIME type strings
    - **Property 8: File Size Validation** — random integers 0–20MB, threshold at 5MB
    - **Property 10: Date Format Validation** — random date strings including invalid dates
    - Minimum 100 iterations each
    - **Validates: Requirements 2.9, 2.11, 3.1, 3.2, 3.3, 3.5, 3.6, 8.3, 8.7**

  - [ ]* 1.8 Write property tests for mandatory fields and sanitization (Properties 9, 17)
    - **Property 9: Mandatory Fields Non-Empty After Trim**
    - Generate form objects with random fields set to empty/whitespace, verify rejection
    - **Property 17: Input Sanitization**
    - Generate strings with embedded script tags, NoSQL operators, HTML events; verify safe output
    - Minimum 100 iterations each
    - **Validates: Requirements 8.1, 13.7**

- [x] 2. Implement backend Lambda functions — file upload and registration
  - [x] 2.1 Implement generateUploadUrl Lambda function
    - Create `backend/lambdas/generate_upload_url/handler.py`
    - Accept POST with `{fileType, fileName, contentType, fileSize}` in body
    - Validate content type (png/jpeg/pdf) and file size (≤ 5MB) using shared validators
    - Generate a session-scoped S3 key: `temp/{uuid}/filename`
    - Generate pre-signed PUT URL with 10-minute expiry using boto3 S3 client
    - Return `{uploadUrl, fileKey}` with CORS headers
    - Handle errors: invalid type → 400, size exceeded → 400, S3 error → 500
    - _Requirements: 3.1, 3.2, 3.3, 3.5, 3.6, 12.5, 13.6_

  - [x] 2.2 Implement validateAndInitiate Lambda function
    - Create `backend/lambdas/validate_and_initiate/handler.py`
    - Accept POST with full form data + upload file keys in body
    - Run all validators from shared module on form data
    - If validation fails, return 400 with per-field error details
    - Generate sessionId (uuid4) and upiTransactionRef (`BPL-TXN-{short-uuid}`)
    - Store temp session in DynamoDB TempSessions table with TTL (30 min from now)
    - Generate UPI deep link URI: `upi://pay?pa={VPA}&pn={NAME}&am={AMOUNT}&cu=INR&tn={REF}`
    - Generate QR code data (base64-encoded QR image or raw URI for client-side QR rendering)
    - Return `{sessionId, upiDeepLink, qrCodeData, transactionRef}` with CORS headers
    - _Requirements: 2.4, 2.5, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 9.1, 9.2, 9.3, 9.4, 13.7_

  - [ ]* 2.3 Write property test for UPI deep link format (Property 12)
    - **Property 12: UPI Deep Link Format**
    - Generate random VPAs, merchant names, amounts, and transaction refs
    - Verify URI format matches `upi://pay?pa={VPA}&pn={NAME}&am={AMOUNT}&cu=INR&tn={REF}` with correct URL encoding
    - Minimum 100 iterations
    - **Validates: Requirements 9.2**

  - [ ]* 2.4 Write property test for temp session data integrity (Property 13)
    - **Property 13: Temp Session Data Integrity**
    - Generate random valid form payloads (all fields including email)
    - Verify round-trip through session storage preserves all field values identically
    - Minimum 100 iterations
    - **Validates: Requirements 9.4**

- [x] 3. Implement backend Lambda functions — payment webhook and status
  - [x] 3.1 Implement paymentWebhook Lambda function
    - Create `backend/lambdas/payment_webhook/handler.py`
    - Accept POST from UPI Payment Service with payment result payload + signature header
    - Verify webhook signature using HMAC-SHA256 with shared secret
    - If signature invalid: return 401, log IP + timestamp + payload hash, discard payload
    - If payment failed: update temp session status, return 200 (acknowledge receipt)
    - If payment success:
      - Fetch temp session from DynamoDB
      - Generate sequential registration ID using atomic counter (`BPL-{YEAR}-{NNNN}`)
      - Move uploaded files from `temp/{sessionId}/` to `registrations/{registrationId}/` in S3
      - Write permanent registration record to Registrations table
      - Delete temp session record
      - Send confirmation email via SES (registration ID, center, amount, timestamp)
      - Return 200
    - Handle errors: session not found → log + 404, S3 move failure → mark docs status, SES failure → mark email status
    - _Requirements: 9.5, 9.6, 9.7, 9.8, 10.1, 10.2, 10.3, 13.2, 13.3, 13.4, 13.5, 13.6_

  - [x] 3.2 Implement paymentStatus Lambda function
    - Create `backend/lambdas/payment_status/handler.py`
    - Accept GET with `sessionId` path parameter
    - Query TempSessions table for session status
    - Query Registrations table for completed registration (by transaction ref)
    - Return `{status: "pending" | "success" | "failed" | "expired", registrationId?}` with CORS headers
    - _Requirements: 9.4, 9.9_

  - [ ]* 3.3 Write property test for payment webhook signature verification (Property 16)
    - **Property 16: Payment Webhook Signature Verification**
    - Generate random payloads, compute correct HMAC with known secret
    - Also generate wrong HMACs (modified payload, wrong secret, truncated signature)
    - Verify function accepts only correctly-signed payloads
    - Minimum 100 iterations
    - **Validates: Requirements 13.3, 13.4**

  - [ ]* 3.4 Write property test for registration persistence gate (Property 14)
    - **Property 14: Registration Persistence Requires Payment Success**
    - Generate random sessions with/without payment success webhook
    - Verify permanent record exists iff valid payment webhook received
    - Minimum 100 iterations
    - **Validates: Requirements 9.5, 9.8**

- [x] 4. Checkpoint - Core backend validation
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Implement backend Lambda functions — export and email
  - [x] 5.1 Implement exportToSheets Lambda function (DynamoDB Stream trigger)
    - Create `backend/lambdas/export_to_sheets/handler.py`
    - Triggered by DynamoDB Streams on Registrations table (INSERT events)
    - Parse stream record to extract registration data
    - Authenticate with Google Sheets API using service account credentials (stored in environment variable or Secrets Manager)
    - Append row with exactly 16 columns in order: registration ID, center, full name, DOB, age, contact number, email, playing role, batting style, bowling style, previous experience, t-shirt size, t-shirt number, UPI transaction ref, payment amount, registration timestamp
    - Retry up to 3 times with 2-second delay on Sheets API failure
    - If all retries fail: update registration `exportStatus` to `exportPending` in DynamoDB
    - _Requirements: 11.1, 11.2, 11.3, 11.4_

  - [x] 5.2 Implement csvExport Lambda function
    - Create `backend/lambdas/csv_export/handler.py`
    - Accept GET request with API key authentication (header-based)
    - Scan Registrations table (paginated for large datasets)
    - Generate CSV with same 16-column structure as Google Sheets export
    - Return CSV content with `Content-Type: text/csv` and `Content-Disposition: attachment` headers
    - _Requirements: 11.5, 13.8_

  - [ ]* 5.3 Write property test for export row column structure (Property 15)
    - **Property 15: Export Row Column Structure**
    - Generate random registration objects with all fields populated
    - Verify export function produces row with exactly 16 columns in correct order
    - Verify both Sheets append payload and CSV row have identical column structure
    - Minimum 100 iterations
    - **Validates: Requirements 11.2, 11.5**

  - [ ]* 5.4 Write unit tests for email confirmation logic
    - Test SES email construction (recipient, subject, body with registration details)
    - Test retry logic (3 retries with 60-second interval)
    - Test failure handling (emailStatus set to "failed" after retries exhausted)
    - _Requirements: 10.2, 10.3, 10.4_

- [x] 6. Implement AWS infrastructure (SAM/CloudFormation template)
  - [x] 6.1 Create SAM template for all AWS resources
    - Create `infrastructure/template.yaml` (AWS SAM)
    - Define DynamoDB tables: TempSessions (with TTL enabled), Registrations (with Stream enabled), Counters
    - Define S3 buckets: static-site (website hosting enabled), documents (with lifecycle rule for temp/ prefix — delete after 1 day, server-side encryption)
    - Define Lambda functions with appropriate IAM roles, environment variables, and memory/timeout settings
    - Define API Gateway REST API with all endpoints, CORS configuration, and API key for CSV export
    - Define CloudFront distribution pointing to static-site S3 bucket (default URL)
    - Define SES email identity (verified sender)
    - Define CloudWatch alarms for free-tier usage monitoring (80% threshold alerts)
    - Define DynamoDB Stream → exportToSheets Lambda event source mapping
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 13.1, 13.5, 13.6_

  - [ ]* 6.2 Write unit tests for infrastructure configuration
    - Test SAM template validity (parse and verify resource definitions)
    - Test DynamoDB table schemas match data models
    - Test Lambda IAM roles follow least privilege
    - Test S3 bucket policies enforce encryption and access restrictions
    - _Requirements: 12.1, 12.2, 13.5, 13.6_

- [x] 7. Checkpoint - Backend complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Implement frontend — form structure and validation
  - [x] 8.1 Create HTML form structure with all fields in correct order
    - Create `frontend/index.html` with semantic HTML5 form
    - Fields in order: Center dropdown (16 options), Full Name input, DOB date picker, Age (read-only calculated), DOB Proof upload, Contact Number (with country code selector + "Not an Indian number" checkbox), Email input, Recent Photo upload, Address Proof upload, Playing Role radios, Batting Style radios, Bowling Style radios, Previous Experience textarea, Grading Session Consent checkbox, T-Shirt Size dropdown, T-Shirt Number input, Terms Consent checkbox, Payment section
    - Mark all mandatory fields with visual indicator (asterisk)
    - Include accessibility attributes (labels, aria-required, aria-describedby for errors)
    - _Requirements: 7.1, 7.2, 7.3, 1.1, 1.2, 1.3, 1.4_

  - [x] 8.2 Implement client-side form validation in JavaScript
    - Create `frontend/js/validators.js` with all validation functions matching backend rules
    - Full name: 1-100 chars, allowed character set
    - DOB: valid calendar date, eligibility check (on/before 1 Jan 1992)
    - Age: auto-calculate on DOB change, display in read-only field
    - Contact number: valid digits for selected country code
    - Email: standard email format validation
    - File uploads: type (png/jpeg/pdf) and size (≤ 5MB) checks
    - Mandatory field check: all required fields non-empty after trim
    - Display inline error messages below fields on blur
    - Highlight erroneous fields with red border
    - Scroll to first error on payment attempt
    - Disable payment button until all validations pass + both consents checked
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 6.5_

  - [x] 8.3 Implement DOB eligibility logic and age auto-calculation in UI
    - On DOB change: calculate age, display in read-only Age field
    - If DOB after 1 Jan 1992: show "You are not eligible" banner, disable all fields below DOB, disable payment
    - If DOB on/before 1 Jan 1992: hide banner, enable subsequent fields
    - _Requirements: 2.3, 2.4, 2.5_

  - [x] 8.4 Implement contact number field with India/international toggle
    - Default country code: +91 (India), locked (not editable)
    - "Not an Indian number" checkbox: when checked, unlock country code dropdown with international codes
    - When unchecked, reset and lock country code to +91
    - Validate phone number based on active country code
    - _Requirements: 2.6, 2.7, 2.8, 2.9_

  - [ ]* 8.5 Write property test for consent gate (Property 11)
    - **Property 11: Consent Gate for Payment**
    - Test all 4 boolean combinations of (gradingConsent, termsConsent)
    - Verify payment button enabled only when both are true
    - Minimum 100 iterations (exhaustive for small domain)
    - **Validates: Requirements 6.5**

- [x] 9. Implement frontend — file uploads and payment flow
  - [x] 9.1 Implement document upload component with preview
    - Create `frontend/js/upload.js`
    - Support file selection via input, clipboard paste, and camera capture
    - Client-side validation: type check (png/jpeg/pdf) and size check (≤ 5MB)
    - On valid file: call `POST /upload-url` API to get pre-signed URL
    - Upload file directly to S3 using pre-signed PUT URL
    - Display preview (image thumbnail or PDF icon) after successful upload
    - Handle errors: invalid type/size → show error toast, network failure → show retry button
    - Track upload status per field (DOB proof, recent photo, address proof)
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7_

  - [x] 9.2 Implement UPI payment flow (deep link + QR code)
    - Create `frontend/js/payment.js`
    - On "Proceed to Pay" click: collect all form data + file keys, call `POST /register` API
    - Detect mobile vs desktop (user agent or screen width heuristic)
    - Mobile: open UPI deep link URI (`upi://pay?...`) — triggers installed UPI app
    - Desktop: render QR code on screen using a lightweight JS QR library (e.g., qrcode.js)
    - Show "Waiting for payment confirmation..." state
    - Poll `GET /payment-status/{sessionId}` every 5 seconds for up to 5 minutes
    - On success: redirect to confirmation page
    - On failure: show error message with retry option (preserve form data)
    - On timeout (5 min polling / 30 min session): show session expired message
    - If UPI app not found: fall back to QR code display
    - _Requirements: 9.1, 9.2, 9.3, 9.7, 9.8, 9.9_

  - [x] 9.3 Implement registration confirmation page
    - Create confirmation view (same SPA, different state)
    - Display: registration ID, player name, selected center, amount paid
    - Show success message indicating email confirmation will be sent
    - _Requirements: 10.1_

- [x] 10. Implement frontend — styling and responsive design
  - [x] 10.1 Create CSS styles for the registration form
    - Create `frontend/css/styles.css`
    - Mobile-first responsive design (form is primary use case on mobile for UPI)
    - Style form fields: labels, inputs, dropdowns, radio groups, checkboxes, buttons
    - Style error states: red borders, error messages below fields
    - Style eligibility banner (warning/error state)
    - Style payment section: fee display, pay button, QR code area, pending state
    - Style confirmation page
    - Style file upload areas with drag/drop visual cues and preview containers
    - _Requirements: 7.1, 7.2, 7.3, 8.4_

- [x] 11. Checkpoint - Frontend and backend integration complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Integration wiring and end-to-end flow
  - [x] 12.1 Wire frontend API calls to backend endpoints
    - Create `frontend/js/api.js` with functions: `getUploadUrl(fileMetadata)`, `submitRegistration(formData)`, `pollPaymentStatus(sessionId)`
    - Configure API base URL (API Gateway endpoint)
    - Add error handling for network failures, timeouts, and HTTP error responses
    - Add CORS handling on frontend fetch calls
    - _Requirements: 9.1, 9.2, 9.3, 12.4_

  - [x] 12.2 Wire DynamoDB Streams to export Lambda and verify end-to-end export
    - Ensure SAM template has correct event source mapping
    - Verify exportToSheets Lambda receives INSERT events from Registrations table
    - Verify CSV export endpoint returns correct data format
    - _Requirements: 11.1, 11.2, 11.5_

  - [ ]* 12.3 Write integration tests for key flows
    - Test: pre-signed URL generation → file upload → verify file in S3
    - Test: form submission → temp session creation → payment webhook → registration persistence
    - Test: registration persistence → DynamoDB Stream → Sheets export
    - Test: payment status polling returns correct states
    - Use moto (AWS mock) or localstack for AWS service mocking
    - _Requirements: 9.2, 9.4, 9.5, 11.1_

- [x] 13. Final checkpoint - Full system integration
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests use the `hypothesis` library (Python) with minimum 100 iterations per property
- Unit tests use `pytest`
- Frontend is vanilla HTML/CSS/JavaScript (no build step required for static S3 hosting)
- Backend uses Python 3.11+ with boto3 for AWS services
- Infrastructure as Code uses AWS SAM (template.yaml)
- QR code generation on frontend uses a lightweight client-side JS library
- All Lambda functions share common validation/config modules from `backend/shared/`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3", "6.1"] },
    { "id": 3, "tasks": ["1.4", "1.5", "1.6", "1.7", "1.8", "2.1", "8.1"] },
    { "id": 4, "tasks": ["2.2", "8.2", "8.3", "8.4"] },
    { "id": 5, "tasks": ["2.3", "2.4", "3.1", "8.5"] },
    { "id": 6, "tasks": ["3.2", "3.3", "3.4", "9.1"] },
    { "id": 7, "tasks": ["5.1", "5.2", "9.2", "9.3"] },
    { "id": 8, "tasks": ["5.3", "5.4", "6.2", "10.1"] },
    { "id": 9, "tasks": ["12.1", "12.2"] },
    { "id": 10, "tasks": ["12.3"] }
  ]
}
```
