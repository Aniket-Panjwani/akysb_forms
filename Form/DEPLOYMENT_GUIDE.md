# Box Premier League Registration — Deployment Guide

## Prerequisites

Before deploying, ensure you have:

1. **AWS Account** — With free tier access (new accounts get 12 months free)
2. **AWS CLI** — Installed and configured with credentials
3. **AWS SAM CLI** — For building and deploying the serverless stack
4. **Python 3.11+** — For Lambda functions
5. **A UPI Merchant VPA** — Your UPI payment address (e.g., `yourname@upi`)
6. **Google Cloud Service Account** — For Sheets API integration
7. **Verified Email in AWS SES** — For sending confirmation emails

---

## Step 1: Install Required Tools

### AWS CLI
```bash
# Windows (using MSI installer)
# Download from: https://aws.amazon.com/cli/
# Or via winget:
winget install Amazon.AWSCLI
```

### AWS SAM CLI
```bash
# Windows (using MSI installer)
# Download from: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html
# Or via winget:
winget install Amazon.SAM-CLI
```

### Verify installations
```bash
aws --version
sam --version
python --version
```

---

## Step 2: Configure AWS Credentials

```bash
aws configure
```

Enter:
- AWS Access Key ID
- AWS Secret Access Key
- Default region: `ap-south-1` (Mumbai, closest for India)
- Default output: `json`

---

## Step 3: Verify Email in AWS SES

Before SES can send emails, you must verify the sender address:

```bash
aws ses verify-email-identity --email-address noreply@yourdomain.com --region ap-south-1
```

Check your inbox and click the verification link.

> **Note:** In SES sandbox mode, you can only send to verified email addresses. For production, request "Production Access" from the AWS SES console.

---

## Step 4: Set Up Google Sheets Integration

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (free)
3. Enable the **Google Sheets API**
4. Create a **Service Account** → Download the JSON key file
5. Create a Google Sheet for registration data
6. Share the Google Sheet with the service account email (found in the JSON key)
7. Copy the Spreadsheet ID from the Sheet URL: `https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit`

Store the service account credentials in AWS Secrets Manager:
```bash
aws secretsmanager create-secret --name bpl/google-sheets-credentials --secret-string file://path-to-service-account-key.json --region ap-south-1
```

---

## Step 5: Build and Deploy

From the project root:

```bash
cd infrastructure

sam build

sam deploy --guided
```

During guided deployment, provide these parameters:

| Parameter | Value |
|-----------|-------|
| Stack Name | `bpl-registration` |
| Region | `ap-south-1` |
| SESFromEmail | Your verified email |
| UPIMerchantVPA | Your UPI VPA (e.g., `yourname@okaxis`) |
| UPIMerchantName | `Box Premier League` |
| RegistrationFeeAmount | `1500` (or your fee) |
| OrganizerEmail | Email for CloudWatch alerts |
| UPIWebhookSecret | A strong random secret for webhook verification |
| GoogleSheetsSpreadsheetId | Your Google Sheet ID |

Confirm and wait for deployment (takes 3-5 minutes).

---

## Step 6: Deploy Frontend to S3

After SAM deployment, note the output values:
- `StaticSiteBucketName` — S3 bucket for your frontend
- `CloudFrontURL` — Your form's public URL
- `ApiEndpoint` — Backend API URL

### Update the API base URL in the frontend:

Edit `frontend/js/api.js` or add a config before the scripts in `index.html`:

```html
<script>
  window.BPLConfig = {
    apiBaseUrl: 'https://YOUR-API-ID.execute-api.ap-south-1.amazonaws.com/prod'
  };
</script>
```

### Upload frontend files to S3:

```bash
aws s3 sync frontend/ s3://YOUR-STATIC-SITE-BUCKET-NAME/ --region ap-south-1
```

---

## Step 7: Invalidate CloudFront Cache (after updates)

```bash
aws cloudfront create-invalidation --distribution-id YOUR-DISTRIBUTION-ID --paths "/*"
```

---

## Step 8: Configure UPI Payment Verification

For automated payment verification via webhook, you'll need a UPI Payment Service Provider. Options:

### Option A: Cashfree (Recommended for UPI-only)
1. Sign up at [cashfree.com](https://www.cashfree.com/)
2. Get API keys (test mode first)
3. Configure webhook URL: `https://YOUR-API-ID.execute-api.ap-south-1.amazonaws.com/prod/payment-webhook`
4. Set the webhook secret in `UPIWebhookSecret` parameter

### Option B: Manual Verification (Zero Cost)
- Skip webhook integration
- Player screenshots payment confirmation
- Organizer verifies via bank statement

---

## Step 9: Test the System

1. Open the CloudFront URL from deployment outputs
2. Fill the form with test data
3. For payment testing:
   - Use test mode in your UPI provider
   - Or use the manual verification flow
4. Check Google Sheet for exported data
5. Check email inbox for confirmation

---

## Cost Summary (Post-Deployment)

| Service | Monthly Cost (500 registrations) |
|---------|------|
| Lambda | ₹0 (free tier) |
| DynamoDB | ₹0 (free tier) |
| S3 | ₹0 (free tier) |
| CloudFront | ₹0 (free tier) |
| API Gateway | ₹0 (first 12 months) |
| SES | ₹0 (200 emails/day free) |
| UPI Payment | ₹0 (no transaction fee) |
| **Total** | **₹0** |

---

## Updating Center Names

Edit `backend/shared/config.py` and change the `CENTERS` list to your actual center names. Also update the dropdown options in `frontend/index.html`.

Then redeploy:
```bash
cd infrastructure
sam build && sam deploy
aws s3 sync frontend/ s3://YOUR-BUCKET/ --region ap-south-1
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| CORS errors in browser | Check API Gateway CORS config in SAM template |
| SES "Email not verified" | Verify sender AND recipient emails in sandbox mode |
| Lambda timeout | Increase timeout in template.yaml (default: 30s) |
| S3 upload fails | Check CORS on documents bucket, verify pre-signed URL |
| Google Sheets not updating | Check service account permissions, verify spreadsheet sharing |
| CloudFront shows old content | Run cache invalidation command above |

---

## Cleanup (Delete All Resources)

```bash
aws cloudformation delete-stack --stack-name bpl-registration --region ap-south-1
```

This removes all AWS resources created by the deployment.
