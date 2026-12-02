"""Reviews-specific application exceptions.

These exceptions are raised by the ReviewService and Reviews repository
layers and translated into HTTP responses by the router layer. Keeping
them separate from HTTP-specific exceptions keeps business logic
independent of the transport layer.
"""


class ReviewError(Exception):
    """Base exception for all review-related errors."""

    pass


class ReviewNotFoundError(ReviewError):
    """Raised when a review with the given ID does not exist."""

    def __init__(self, review_id: str):
        self.review_id = review_id
        super().__init__(f"Review not found: {review_id}")


class ReviewOwnershipError(ReviewError):
    """Raised when a user attempts to access a review they do not own."""

    def __init__(self, review_id: str, user_id: str):
        self.review_id = review_id
        self.user_id = user_id
        super().__init__(
            f"Review {review_id} does not belong to user {user_id}"
        )


class ReviewNotEditableError(ReviewError):
    """Raised when a review cannot be edited (outside 30-day window or deleted)."""

    def __init__(self, review_id: str, reason: str):
        self.review_id = review_id
        self.reason = reason
        super().__init__(f"Review {review_id} is not editable: {reason}")


class ReviewDuplicateError(ReviewError):
    """Raised when a user attempts to create a duplicate review for a target."""

    def __init__(self, target_id: str, user_id: str):
        self.target_id = target_id
        self.user_id = user_id
        super().__init__(
            f"User {user_id} already has a review for target {target_id}"
        )


class ReviewIneligibleError(ReviewError):
    """Raised when a user is not eligible to review a target."""

    def __init__(self, user_id: str, target_id: str, reason: str):
        self.user_id = user_id
        self.target_id = target_id
        self.reason = reason
        super().__init__(
            f"User {user_id} is not eligible to review target {target_id}: {reason}"
        )


class ResponseNotFoundError(ReviewError):
    """Raised when a seller response with the given ID does not exist."""

    def __init__(self, response_id: str):
        self.response_id = response_id
        super().__init__(f"Response not found: {response_id}")


class ResponseOwnershipError(ReviewError):
    """Raised when a user attempts to access a response they do not own."""

    def __init__(self, response_id: str, seller_id: str):
        self.response_id = response_id
        self.seller_id = seller_id
        super().__init__(
            f"Response {response_id} does not belong to seller {seller_id}"
        )


class ResponseNotEditableError(ReviewError):
    """Raised when a response cannot be edited."""

    def __init__(self, response_id: str, reason: str):
        self.response_id = response_id
        self.reason = reason
        super().__init__(f"Response {response_id} is not editable: {reason}")


class ReportNotFoundError(ReviewError):
    """Raised when a report with the given ID does not exist."""

    def __init__(self, report_id: str):
        self.report_id = report_id
        super().__init__(f"Report not found: {report_id}")


class DuplicateReportError(ReviewError):
    """Raised when a user attempts to report the same target twice."""

    def __init__(self, target_id: str, reporter_id: str):
        self.target_id = target_id
        self.reporter_id = reporter_id
        super().__init__(
            f"User {reporter_id} has already reported target {target_id}"
        )


class SelfReportError(ReviewError):
    """Raised when a user attempts to report their own content."""

    def __init__(self, user_id: str):
        self.user_id = user_id
        super().__init__(f"User {user_id} cannot report their own content")


class AppealNotFoundError(ReviewError):
    """Raised when an appeal with the given ID does not exist."""

    def __init__(self, appeal_id: str):
        self.appeal_id = appeal_id
        super().__init__(f"Appeal not found: {appeal_id}")


class DuplicateAppealError(ReviewError):
    """Raised when a user attempts to appeal the same target twice."""

    def __init__(self, target_id: str, appellant_id: str):
        self.target_id = target_id
        self.appellant_id = appellant_id
        super().__init__(
            f"User {appellant_id} has already appealed target {target_id}"
        )


class AppealDecisionError(ReviewError):
    """Raised when an appeal decision violates business rules."""

    def __init__(self, message: str):
        super().__init__(message)


class ModerationError(ReviewError):
    """Raised when a moderation operation violates business rules."""

    def __init__(self, message: str):
        super().__init__(message)


class UnauthorizedModerationError(ReviewError):
    """Raised when a non-moderator attempts a moderation action."""

    def __init__(self, user_id: str):
        self.user_id = user_id
        super().__init__(
            f"User {user_id} is not authorized to perform moderation actions"
        )
