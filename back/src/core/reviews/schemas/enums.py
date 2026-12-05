"""Review status, report status, appeal status, and report reason enums."""

from enum import Enum


class ReviewStatus(str, Enum):
    """Review publication/moderation status values."""

    PUBLISHED = "published"
    HIDDEN = "hidden"
    DELETED = "deleted"


class ReportStatus(str, Enum):
    """Report processing status values."""

    PENDING = "pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class AppealStatus(str, Enum):
    """Appeal processing status values."""

    PENDING = "pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ReportReason(str, Enum):
    """Predefined report reason categories."""

    OFFENSIVE_ABUSIVE_CONTENT = "offensive_abusive_content"
    SPAM_ADVERTISING = "spam_advertising"
    FALSE_MISLEADING_INFORMATION = "false_misleading_information"
    CONFLICT_OF_INTEREST_FRAUDULENT_REVIEW = "conflict_of_interest_fraudulent_review"
    IRRELEVANT_CONTENT = "irrelevant_content"
    OTHER = "other"
