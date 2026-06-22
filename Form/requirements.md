# Requirements Document

## Introduction

A custom registration system for the "Box Premier League" cricket tournament. The system provides a web-based individual player registration form that captures personal details, cricket-specific information, document uploads, and consent acknowledgments. The form integrates with a UPI deep link payment flow (opening the player's UPI app directly) to collect a fixed registration fee with near-zero transaction cost, and only persists form data after automated payment verification. The solution is hosted on AWS using free-tier or minimal-cost services (served via CloudFront default URL), and submitted registrations are exported to a spreadsheet for organizer review. Registration confirmation is sent via email using AWS SES.

## Glossary

- **Registration_Form**: The web-based form that captures individual player information for the Box Premier League
- **UPI_Payment_Service**: The UPI verification provider that generates UPI deep links/intents, provides payment status webhooks, and enables automated verification of UPI transactions at near-zero cost
- **Registration_System**: The backend system hosted on AWS that validates, processes, and stores registration data
- **Organizer**: The tournament administrator who reviews and manages submitted registrations
- **Player**: The individual participant who fills out the registration form and makes the payment
- **Registration_Store**: The AWS DynamoDB table (free tier) that persists confirmed registration data
- **Spreadsheet_Exporter**: The component that exports registration data to Google Sheets or CSV format
- **Email_Confirmation_Service**: The component responsible for sending payment and registration confirmation emails to the Player via AWS SES (free tier)
- **File_Upload_Service**: The component that handles document uploads (DOB proof, recent photo, address proof) and stores them in AWS S3
- **Center**: One of 16 predefined community locations from which players participate; used to identify which community a Player belongs to
- **Grading_Session**: A mandatory assessment session that registered players must attend for skill evaluation
- **UPI_Deep_Link**: A URI in the format `upi://pay?pa=VPA&pn=NAME&am=AMOUNT&cu=INR&tn=NOTE` that opens the player's installed UPI app (Google Pay, PhonePe, Paytm, etc.) directly for payment
- **UPI_QR_Code**: A QR code representation of the UPI payment link displayed for desktop users to scan with their phone's UPI app

## Requirements

### Requirement 1: Center Identification

**User Story:** As a Player, I want to select my center, so that the Organizer can identify which community location I belong to.

#### Acceptance Criteria

1. THE Registration_Form SHALL display a dropdown field labeled "Center" as the first field on the form
2. THE Registration_Form SHALL populate the Center dropdown with exactly 16 predefined community center locations configured by the Organizer
3. THE Registration_Form SHALL allow the Player to select exactly one center that the Player belongs to
4. THE Registration_Form SHALL require the Player to select a center before proceeding with the rest of the form

### Requirement 2: Personal Details Capture

**User Story:** As a Player, I want to provide my personal information, so that the Organizer can identify and contact me.

#### Acceptance Criteria

1. THE Registration_Form SHALL capture the Player's full name as a text input field (maximum 100 characters)
2. THE Registration_Form SHALL capture the Player's date of birth using a date selector input
3. WHEN the Player selects a date of birth, THE Registration_Form SHALL auto-calculate and display the Player's age in a read-only field
4. WHEN the Player selects a date of birth that is after 1 January 1992, THE Registration_Form SHALL display the message "You are not eligible" and SHALL prevent form submission
5. WHEN the Player selects a date of birth that is on or before 1 January 1992, THE Registration_Form SHALL allow the Player to continue with form submission
6. THE Registration_Form SHALL display a contact number field with the country code defaulting to +91 (India)
7. WHEN the "Not an Indian number" checkbox is unchecked, THE Registration_Form SHALL lock the country code to +91 and prevent the Player from changing the country code
8. WHEN the Player checks the "Not an Indian number" checkbox, THE Registration_Form SHALL enable a country code selection dropdown allowing the Player to choose any international country code
9. THE Registration_Form SHALL validate the contact number as a valid phone number based on the selected country code
10. THE Registration_Form SHALL capture the Player's email address as a text input field
11. THE Registration_Form SHALL validate the email address using standard email format validation (RFC 5322 compliant pattern)

### Requirement 3: Document Uploads

**User Story:** As a Player, I want to upload required identity documents, so that the Organizer can verify my eligibility and identity.

#### Acceptance Criteria

1. THE Registration_Form SHALL provide a "Date of Birth Proof" upload field that accepts files in PNG, JPEG, and PDF formats
2. THE Registration_Form SHALL provide a "Recent Photo" upload field that accepts files in PNG, JPEG, and PDF formats
3. THE Registration_Form SHALL provide an "Address Proof" upload field that accepts files in PNG, JPEG, and PDF formats
4. THE Registration_Form SHALL allow each upload field to accept files via file selection, screenshot paste, or camera capture
5. IF the Player uploads a file that is not in PNG, JPEG, or PDF format, THEN THE Registration_Form SHALL reject the upload and display an error message indicating the accepted file formats
6. IF the Player uploads a file that exceeds 5MB, THEN THE Registration_Form SHALL reject the upload and display an error message indicating the maximum allowed file size
7. THE Registration_Form SHALL display a preview of each uploaded file after successful selection

### Requirement 4: Cricket-Specific Information

**User Story:** As a Player, I want to specify my cricket skills and preferences, so that the Organizer can categorize and grade me appropriately.

#### Acceptance Criteria

1. THE Registration_Form SHALL capture the Player's playing role using radio buttons with the options: Batter, Bowler, All-Rounder, Wicket-Keeper
2. THE Registration_Form SHALL require the Player to select exactly one playing role
3. THE Registration_Form SHALL capture the Player's batting style using radio buttons with the options: Right-Handed, Left-Handed
4. THE Registration_Form SHALL require the Player to select exactly one batting style
5. THE Registration_Form SHALL capture the Player's bowling style using radio buttons with the options: Right Arm Pace, Left Arm Pace, Right Arm Spin, Left Arm Spin, Right Hand Swing, Left Hand Swing, Not Applicable, All
6. THE Registration_Form SHALL require the Player to select exactly one bowling style
7. THE Registration_Form SHALL capture the Player's previous cricket experience as a free-text textarea input

### Requirement 5: T-Shirt Preferences

**User Story:** As a Player, I want to specify my t-shirt size and preferred number, so that tournament organizers can prepare my kit.

#### Acceptance Criteria

1. THE Registration_Form SHALL capture the Player's t-shirt size from a selection field with standard size options
2. THE Registration_Form SHALL require the Player to select exactly one t-shirt size
3. THE Registration_Form SHALL capture the Player's preferred t-shirt number as a numeric input field
4. THE Registration_Form SHALL require the Player to enter a t-shirt number

### Requirement 6: Consent and Agreements

**User Story:** As a Player, I want to acknowledge the grading session requirement and terms, so that I confirm my commitment to participate.

#### Acceptance Criteria

1. THE Registration_Form SHALL display a "Grading Session Consent" checkbox with text indicating the Player agrees to be present for the grading session
2. THE Registration_Form SHALL require the Player to check the Grading Session Consent checkbox before proceeding to payment
3. THE Registration_Form SHALL display a "Terms & Conditions Consent" checkbox as the final consent field before payment
4. THE Registration_Form SHALL require the Player to check the Terms & Conditions Consent checkbox before proceeding to payment
5. IF the Player has not checked both consent checkboxes, THEN THE Registration_Form SHALL disable the payment button and display a message indicating that all consents are required

### Requirement 7: Form Field Order and Layout

**User Story:** As a Player, I want the form to present fields in a logical sequence, so that I can complete registration efficiently.

#### Acceptance Criteria

1. THE Registration_Form SHALL present fields in the following order: Center, Full Name, Date of Birth, Age (auto-calculated), Date of Birth Proof, Contact Number, Email Address, Recent Photo, Address Proof, Playing Role, Batting Style, Bowling Style, Previous Cricket Experience, Grading Session Consent, T-Shirt Size, T-Shirt Number, Terms & Conditions Consent, Payment
2. THE Registration_Form SHALL clearly label each field with its purpose
3. THE Registration_Form SHALL mark all mandatory fields with a visual indicator

### Requirement 8: Form Validation

**User Story:** As an Organizer, I want the form to enforce data quality rules, so that I receive complete and valid registrations.

#### Acceptance Criteria

1. THE Registration_Form SHALL validate that all mandatory fields are non-empty (after trimming whitespace) before enabling the payment step
2. THE Registration_Form SHALL validate the full name field contains only alphabetic characters, spaces, and common name punctuation (period, hyphen, apostrophe)
3. THE Registration_Form SHALL validate that the date of birth field contains a valid calendar date
4. IF any validation error exists, THEN THE Registration_Form SHALL visually indicate each erroneous field with a distinct border or background color and display a per-field error message describing the specific validation failure
5. WHEN a field loses focus or the Player attempts to proceed to payment, THE Registration_Form SHALL trigger validation on the affected field and display any errors within 1 second
6. IF the Player attempts to proceed to payment while any mandatory field is empty or any validation error exists, THEN THE Registration_Form SHALL keep the payment button disabled and scroll to the first erroneous field
7. THE Registration_Form SHALL validate the email address field conforms to standard email format (contains exactly one @ symbol, valid domain portion)

### Requirement 9: Payment Integration via UPI Deep Link

**User Story:** As a Player, I want to pay the registration fee directly through my UPI app at zero transaction cost, so that my registration is confirmed without additional payment gateway charges.

#### Acceptance Criteria

1. WHEN all form validations pass and both consent checkboxes are checked, THE Registration_Form SHALL display the fixed registration fee amount and enable a "Proceed to Pay" button
2. WHEN the Player clicks "Proceed to Pay" on a mobile device, THE Registration_System SHALL generate a UPI_Deep_Link containing the merchant VPA, merchant name, registration fee amount, currency (INR), and a unique transaction reference note, and SHALL open the Player's UPI app via the deep link
3. WHEN the Player clicks "Proceed to Pay" on a desktop device, THE Registration_System SHALL display a UPI_QR_Code encoding the same UPI payment information for the Player to scan with a UPI app
4. WHILE the payment is in progress, THE Registration_System SHALL hold the form data in a temporary session without persisting it to the Registration_Store
5. WHEN the UPI_Payment_Service sends a payment success webhook with a valid transaction ID, THE Registration_System SHALL persist the form data along with the UPI transaction reference to the Registration_Store
6. WHEN the UPI_Payment_Service sends a payment success webhook, THE Registration_System SHALL store all uploaded files (DOB proof, recent photo, address proof) permanently in the File_Upload_Service
7. IF the UPI_Payment_Service sends a payment failure or timeout notification, THEN THE Registration_System SHALL display an error message indicating the payment was unsuccessful, and allow the Player to retry payment without re-filling the form
8. THE Registration_Form SHALL submit the registration data ONLY after successful payment confirmation from the UPI_Payment_Service
9. IF the payment session has no confirmation for 30 minutes, THEN THE Registration_System SHALL discard the temporary session data and display a session expired message when the Player returns
10. THE UPI_Payment_Service SHALL incur near-zero transaction cost (no percentage-based charges per transaction) for UPI payments

### Requirement 10: Registration Confirmation via Email

**User Story:** As a Player, I want to receive an email confirmation after successful registration, so that I have proof of enrollment.

#### Acceptance Criteria

1. WHEN payment is confirmed and form data is persisted, THE Email_Confirmation_Service SHALL display a registration success page containing the unique registration ID, Player name, selected center, and payment amount
2. WHEN payment is confirmed, THE Email_Confirmation_Service SHALL send a confirmation email to the Player's registered email address within 5 minutes containing the registration ID, center name, payment amount, and registration timestamp
3. IF the confirmation email fails to send, THEN THE Email_Confirmation_Service SHALL retry sending up to 3 times with a 60-second interval between attempts and log the failure for Organizer review
4. THE Email_Confirmation_Service SHALL use AWS SES (Simple Email Service) free tier (62,000 emails/month when sent from an EC2 instance, or 200 emails/day from sandbox) for sending confirmation emails

### Requirement 11: Registration Data Export

**User Story:** As an Organizer, I want to view all registrations in a spreadsheet format, so that I can manage players and plan the tournament.

#### Acceptance Criteria

1. WHEN a new registration is persisted, THE Spreadsheet_Exporter SHALL append the registration data to a Google Sheet via the Google Sheets API within 30 seconds of the registration being stored in the Registration_Store
2. THE Spreadsheet_Exporter SHALL format each registration as one row per player with the following columns: registration ID, center, full name, date of birth, age, contact number, email address, playing role, batting style, bowling style, previous cricket experience, t-shirt size, t-shirt number, UPI transaction reference, payment amount, and registration timestamp
3. IF the Google Sheets API does not respond within 10 seconds or returns an HTTP error, THEN THE Spreadsheet_Exporter SHALL retry the request up to 3 times with a 2-second delay between attempts
4. IF all retry attempts to the Google Sheets API fail, THEN THE Spreadsheet_Exporter SHALL mark the registration as pending export in the Registration_Store and make the data available through a manual CSV export endpoint
5. WHEN the Organizer requests a CSV export, THE Spreadsheet_Exporter SHALL generate a CSV file containing all registrations with one row per player and the same column structure as the Google Sheet

### Requirement 12: AWS Hosting with Minimal Cost

**User Story:** As an Organizer, I want the solution hosted on AWS at minimal or zero cost, so that tournament expenses remain low.

#### Acceptance Criteria

1. THE Registration_System SHALL use AWS Lambda (free tier: 1M requests/month) for backend processing
2. THE Registration_System SHALL use Amazon DynamoDB (free tier: 25GB storage, 25 read/write capacity units) for data persistence
3. THE Registration_Form SHALL be hosted as a static website on Amazon S3 (free tier: 5GB storage) with Amazon CloudFront default URL (e.g., d1234abcdef.cloudfront.net) for delivery
4. THE Registration_System SHALL use Amazon API Gateway (free tier: 1M API calls/month for first 12 months) for REST API endpoints
5. THE File_Upload_Service SHALL use Amazon S3 for storing uploaded documents (DOB proof, recent photo, address proof)
6. THE Registration_System SHALL remain within AWS Free Tier limits for up to 500 individual player registrations per tournament season, where each registration generates no more than 10 API calls and 5 Lambda invocations
7. IF any AWS service usage reaches 80% of its free-tier quota, THEN THE Registration_System SHALL send an alert notification to the Organizer's email address indicating the service name and current usage percentage
8. IF an AWS service free-tier limit is exceeded, THEN THE Registration_System SHALL continue to accept registrations and the Organizer SHALL be notified that billing charges may apply
9. THE Email_Confirmation_Service SHALL use AWS SES free tier for sending registration confirmation emails

### Requirement 13: Security and Data Protection

**User Story:** As a Player, I want my personal data and uploaded documents to be secure, so that my information is not exposed to unauthorized parties.

#### Acceptance Criteria

1. THE Registration_Form SHALL be served over HTTPS via the CloudFront default URL, and all HTTP requests SHALL be redirected to HTTPS
2. THE Registration_System SHALL not store any payment credentials; all UPI payment processing SHALL be handled by the UPI_Payment_Service
3. WHEN a payment success webhook is received from the UPI_Payment_Service, THE Registration_System SHALL validate the webhook using the UPI_Payment_Service's signature verification mechanism before processing the payload
4. IF an invalid payment webhook signature is received, THEN THE Registration_System SHALL reject the webhook with an unauthorized response, discard the payload without persisting any data, and log the incident including timestamp and originating IP address
5. THE Registration_System SHALL store all personal data in the Registration_Store with server-side encryption enabled at rest
6. THE File_Upload_Service SHALL store all uploaded documents with server-side encryption enabled and access restricted to authenticated Organizer users only
7. THE Registration_System SHALL sanitize all user-submitted text inputs to prevent injection attacks before persisting data to the Registration_Store
8. THE Spreadsheet_Exporter manual CSV export endpoint and the Registration_Store SHALL be accessible only to authenticated Organizer users
9. THE File_Upload_Service SHALL generate time-limited signed URLs for document access, expiring after 1 hour
