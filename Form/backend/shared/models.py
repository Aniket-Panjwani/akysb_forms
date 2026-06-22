"""
Data models for the Box Premier League Registration System.

Python dataclasses matching DynamoDB table schemas for TempSession,
Registration, and FormData.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FormData:
    """Player registration form data captured during form submission."""

    center: str
    fullName: str
    dateOfBirth: str  # ISO format: YYYY-MM-DD
    age: int
    contactNumber: str
    countryCode: str
    email: str
    playingRole: str
    battingStyle: str
    bowlingStyle: str
    previousExperience: str
    tShirtSize: str
    tShirtNumber: int
    gradingConsent: bool
    termsConsent: bool


@dataclass
class UploadKeys:
    """S3 keys for uploaded documents."""

    dobProof: str
    recentPhoto: str
    addressProof: str


@dataclass
class TempSession:
    """
    Temporary session stored in DynamoDB during payment flow.

    Holds form data and upload keys until payment is confirmed.
    Auto-deleted by DynamoDB TTL after 30 minutes.
    """

    sessionId: str
    createdAt: str  # ISO-8601 timestamp
    ttl: int  # Unix timestamp for DynamoDB TTL
    upiTransactionRef: str
    formData: FormData
    uploadKeys: UploadKeys

    def to_dynamodb_item(self) -> dict:
        """Convert to DynamoDB item format."""
        return {
            "sessionId": self.sessionId,
            "createdAt": self.createdAt,
            "ttl": self.ttl,
            "upiTransactionRef": self.upiTransactionRef,
            "formData": {
                "center": self.formData.center,
                "fullName": self.formData.fullName,
                "dateOfBirth": self.formData.dateOfBirth,
                "age": self.formData.age,
                "contactNumber": self.formData.contactNumber,
                "countryCode": self.formData.countryCode,
                "email": self.formData.email,
                "playingRole": self.formData.playingRole,
                "battingStyle": self.formData.battingStyle,
                "bowlingStyle": self.formData.bowlingStyle,
                "previousExperience": self.formData.previousExperience,
                "tShirtSize": self.formData.tShirtSize,
                "tShirtNumber": self.formData.tShirtNumber,
                "gradingConsent": self.formData.gradingConsent,
                "termsConsent": self.formData.termsConsent,
            },
            "uploadKeys": {
                "dobProof": self.uploadKeys.dobProof,
                "recentPhoto": self.uploadKeys.recentPhoto,
                "addressProof": self.uploadKeys.addressProof,
            },
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict) -> "TempSession":
        """Create TempSession from DynamoDB item."""
        form_data = FormData(
            center=item["formData"]["center"],
            fullName=item["formData"]["fullName"],
            dateOfBirth=item["formData"]["dateOfBirth"],
            age=item["formData"]["age"],
            contactNumber=item["formData"]["contactNumber"],
            countryCode=item["formData"]["countryCode"],
            email=item["formData"]["email"],
            playingRole=item["formData"]["playingRole"],
            battingStyle=item["formData"]["battingStyle"],
            bowlingStyle=item["formData"]["bowlingStyle"],
            previousExperience=item["formData"]["previousExperience"],
            tShirtSize=item["formData"]["tShirtSize"],
            tShirtNumber=item["formData"]["tShirtNumber"],
            gradingConsent=item["formData"]["gradingConsent"],
            termsConsent=item["formData"]["termsConsent"],
        )
        upload_keys = UploadKeys(
            dobProof=item["uploadKeys"]["dobProof"],
            recentPhoto=item["uploadKeys"]["recentPhoto"],
            addressProof=item["uploadKeys"]["addressProof"],
        )
        return cls(
            sessionId=item["sessionId"],
            createdAt=item["createdAt"],
            ttl=item["ttl"],
            upiTransactionRef=item["upiTransactionRef"],
            formData=form_data,
            uploadKeys=upload_keys,
        )


@dataclass
class Documents:
    """S3 keys for permanently stored registration documents."""

    dobProof: str
    recentPhoto: str
    addressProof: str


@dataclass
class Registration:
    """
    Permanent registration record stored in DynamoDB after payment confirmation.

    Contains all player information, payment details, and processing statuses.
    """

    registrationId: str  # Format: BPL-{YEAR}-{NNNN}
    center: str
    fullName: str
    dateOfBirth: str  # ISO format: YYYY-MM-DD
    age: int
    contactNumber: str
    countryCode: str
    email: str
    playingRole: str
    battingStyle: str
    bowlingStyle: str
    previousExperience: str
    tShirtSize: str
    tShirtNumber: int
    gradingConsent: bool
    termsConsent: bool
    upiTransactionRef: str
    paymentAmount: int
    paymentStatus: str  # "success" | "failed" | "pending"
    registrationTimestamp: str  # ISO-8601
    documents: Documents
    exportStatus: str = "exportPending"  # "exported" | "exportPending" | "exportFailed"
    emailStatus: str = "pending"  # "sent" | "pending" | "failed"
    emailRetryCount: int = 0

    def to_dynamodb_item(self) -> dict:
        """Convert to DynamoDB item format."""
        return {
            "registrationId": self.registrationId,
            "center": self.center,
            "fullName": self.fullName,
            "dateOfBirth": self.dateOfBirth,
            "age": self.age,
            "contactNumber": self.contactNumber,
            "countryCode": self.countryCode,
            "email": self.email,
            "playingRole": self.playingRole,
            "battingStyle": self.battingStyle,
            "bowlingStyle": self.bowlingStyle,
            "previousExperience": self.previousExperience,
            "tShirtSize": self.tShirtSize,
            "tShirtNumber": self.tShirtNumber,
            "gradingConsent": self.gradingConsent,
            "termsConsent": self.termsConsent,
            "upiTransactionRef": self.upiTransactionRef,
            "paymentAmount": self.paymentAmount,
            "paymentStatus": self.paymentStatus,
            "registrationTimestamp": self.registrationTimestamp,
            "documents": {
                "dobProof": self.documents.dobProof,
                "recentPhoto": self.documents.recentPhoto,
                "addressProof": self.documents.addressProof,
            },
            "exportStatus": self.exportStatus,
            "emailStatus": self.emailStatus,
            "emailRetryCount": self.emailRetryCount,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict) -> "Registration":
        """Create Registration from DynamoDB item."""
        documents = Documents(
            dobProof=item["documents"]["dobProof"],
            recentPhoto=item["documents"]["recentPhoto"],
            addressProof=item["documents"]["addressProof"],
        )
        return cls(
            registrationId=item["registrationId"],
            center=item["center"],
            fullName=item["fullName"],
            dateOfBirth=item["dateOfBirth"],
            age=item["age"],
            contactNumber=item["contactNumber"],
            countryCode=item["countryCode"],
            email=item["email"],
            playingRole=item["playingRole"],
            battingStyle=item["battingStyle"],
            bowlingStyle=item["bowlingStyle"],
            previousExperience=item["previousExperience"],
            tShirtSize=item["tShirtSize"],
            tShirtNumber=item["tShirtNumber"],
            gradingConsent=item["gradingConsent"],
            termsConsent=item["termsConsent"],
            upiTransactionRef=item["upiTransactionRef"],
            paymentAmount=item["paymentAmount"],
            paymentStatus=item["paymentStatus"],
            registrationTimestamp=item["registrationTimestamp"],
            documents=documents,
            exportStatus=item.get("exportStatus", "exportPending"),
            emailStatus=item.get("emailStatus", "pending"),
            emailRetryCount=item.get("emailRetryCount", 0),
        )

    def to_export_row(self) -> list:
        """
        Convert to a list of 16 column values for Google Sheets/CSV export.

        Column order: registration ID, center, full name, date of birth, age,
        contact number, email address, playing role, batting style, bowling style,
        previous cricket experience, t-shirt size, t-shirt number,
        UPI transaction reference, payment amount, registration timestamp.
        """
        return [
            self.registrationId,
            self.center,
            self.fullName,
            self.dateOfBirth,
            self.age,
            self.contactNumber,
            self.email,
            self.playingRole,
            self.battingStyle,
            self.bowlingStyle,
            self.previousExperience,
            self.tShirtSize,
            self.tShirtNumber,
            self.upiTransactionRef,
            self.paymentAmount,
            self.registrationTimestamp,
        ]
