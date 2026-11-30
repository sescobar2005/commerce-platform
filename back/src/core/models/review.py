"""Review models for Plataforma de Comercio.

Implements product reviews, store reviews, seller responses, reports,
appeals, and their relationships.

Review lifecycle:
    published -> hidden (moderator) -> published (moderator restore)
    published/deleted -> deleted (author, terminal)
    hidden -> deleted (author, terminal)

A logically deleted review can be replaced by a new review.
A hidden review cannot be replaced by creating another review.
"""

import uuid
from datetime import datetime
from typing import Optional, List

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base


class ProductReview(Base):
    """Product review model.

    Represents a buyer's review of a specific product. One review per
    user per product (enforced by unique constraint). Reviews are
    automatically published on creation.
    """

    __tablename__ = "product_reviews"

    review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review identifier",
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("products.product_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Product being reviewed",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who wrote the review",
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("orders.order_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order containing the purchased product",
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("order_items.order_item_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order item for the reviewed product",
    )
    order_subitem_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("order_subitems.order_subitem_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order subitem (seller) for the reviewed product",
    )
    rating: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Rating from 1 to 5",
    )
    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Review title",
    )
    content: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
        comment="Review content",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="published",
        comment="Review publication status",
    )
    is_verified_purchase: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Whether the reviewer purchased the product",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the review was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Timestamp when the review was last updated",
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the review was logically deleted",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="chk_product_review_rating_range",
        ),
        CheckConstraint(
            "status IN ('published','hidden','deleted')",
            name="chk_product_review_status",
        ),
        UniqueConstraint(
            "product_id",
            "user_id",
            name="uq_product_review_product_user",
        ),
        Index("ix_product_reviews_product_id", "product_id"),
        Index("ix_product_reviews_user_id", "user_id"),
        Index("ix_product_reviews_status", "status"),
        Index("ix_product_reviews_verified", "is_verified_purchase"),
    )

    # Relationships
    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="product_reviews",
        foreign_keys=[product_id],
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="product_reviews",
        foreign_keys=[user_id],
    )
    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="product_reviews",
        foreign_keys=[order_id],
    )
    order_item: Mapped["OrderItem"] = relationship(
        "OrderItem",
        back_populates="product_reviews",
        foreign_keys=[order_item_id],
    )
    order_subitem: Mapped["OrderSubitem"] = relationship(
        "OrderSubitem",
        back_populates="product_reviews",
        foreign_keys=[order_subitem_id],
    )
    reports: Mapped[List["ProductReviewReport"]] = relationship(
        "ProductReviewReport",
        back_populates="product_review",
        foreign_keys="ProductReviewReport.product_review_id",
    )
    appeals: Mapped[List["ProductReviewAppeal"]] = relationship(
        "ProductReviewAppeal",
        back_populates="product_review",
        foreign_keys="ProductReviewAppeal.product_review_id",
    )
    response: Mapped[Optional["ProductReviewResponse"]] = relationship(
        "ProductReviewResponse",
        back_populates="product_review",
        foreign_keys="ProductReviewResponse.product_review_id",
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReview(review_id={self.review_id}, "
            f"product_id={self.product_id}, "
            f"user_id={self.user_id}, "
            f"rating={self.rating}, "
            f"status={self.status})>"
        )


class StoreReview(Base):
    """Store review model.

    Represents a buyer's review of a specific store. One review per
    user per store (enforced by unique constraint). Reviews are
    automatically published on creation.
    """

    __tablename__ = "store_reviews"

    store_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review identifier",
    )
    store_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("stores.store_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Store being reviewed",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who wrote the review",
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("orders.order_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order containing the purchased product from the store",
    )
    order_subitem_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("order_subitems.order_subitem_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order subitem (seller) for the reviewed store",
    )
    rating: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Rating from 1 to 5",
    )
    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Review title",
    )
    content: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
        comment="Review content",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="published",
        comment="Review publication status",
    )
    is_verified_purchase: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Whether the reviewer purchased from the store",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the review was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Timestamp when the review was last updated",
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the review was logically deleted",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="chk_store_review_rating_range",
        ),
        CheckConstraint(
            "status IN ('published','hidden','deleted')",
            name="chk_store_review_status",
        ),
        UniqueConstraint(
            "store_id",
            "user_id",
            name="uq_store_review_store_user",
        ),
        Index("ix_store_reviews_store_id", "store_id"),
        Index("ix_store_reviews_user_id", "user_id"),
        Index("ix_store_reviews_status", "status"),
        Index("ix_store_reviews_verified", "is_verified_purchase"),
    )

    # Relationships
    store: Mapped["Store"] = relationship(
        "Store",
        back_populates="store_reviews",
        foreign_keys=[store_id],
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="store_reviews",
        foreign_keys=[user_id],
    )
    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="store_reviews",
        foreign_keys=[order_id],
    )
    order_subitem: Mapped["OrderSubitem"] = relationship(
        "OrderSubitem",
        back_populates="store_reviews",
        foreign_keys=[order_subitem_id],
    )
    reports: Mapped[List["StoreReviewReport"]] = relationship(
        "StoreReviewReport",
        back_populates="store_review",
        foreign_keys="StoreReviewReport.store_review_id",
    )
    appeals: Mapped[List["StoreReviewAppeal"]] = relationship(
        "StoreReviewAppeal",
        back_populates="store_review",
        foreign_keys="StoreReviewAppeal.store_review_id",
    )
    response: Mapped[Optional["StoreReviewResponse"]] = relationship(
        "StoreReviewResponse",
        back_populates="store_review",
        foreign_keys="StoreReviewResponse.store_review_id",
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReview(store_review_id={self.store_review_id}, "
            f"store_id={self.store_id}, "
            f"user_id={self.user_id}, "
            f"rating={self.rating}, "
            f"status={self.status})>"
        )


class ProductReviewResponse(Base):
    """Seller response to a product review.

    One response per product review. Responses are public and appear
    immediately below their review. Sellers can edit responses for 30
    days after creation and can logically delete them at any time.
    """

    __tablename__ = "product_review_responses"

    response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review response identifier",
    )
    product_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("product_reviews.review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Product review being responded to",
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("sellers.seller_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Seller who wrote the response",
    )
    content: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
        comment="Response content",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="published",
        comment="Response publication status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the response was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Timestamp when the response was last updated",
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the response was logically deleted",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('published','hidden','deleted')",
            name="chk_product_review_response_status",
        ),
        UniqueConstraint(
            "product_review_id",
            name="uq_product_review_response_review",
        ),
        Index("ix_product_review_responses_review_id", "product_review_id"),
        Index("ix_product_review_responses_seller_id", "seller_id"),
        Index("ix_product_review_responses_status", "status"),
    )

    # Relationships
    product_review: Mapped["ProductReview"] = relationship(
        "ProductReview",
        back_populates="response",
        foreign_keys=[product_review_id],
    )
    seller: Mapped["Seller"] = relationship(
        "Seller",
        back_populates="product_review_responses",
        foreign_keys=[seller_id],
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReviewResponse(response_id={self.response_id}, "
            f"product_review_id={self.product_review_id}, "
            f"seller_id={self.seller_id}, "
            f"status={self.status})>"
        )


class StoreReviewResponse(Base):
    """Seller response to a store review.

    One response per store review. Responses are public and appear
    immediately below their review. Sellers can edit responses for 30
    days after creation and can logically delete them at any time.
    """

    __tablename__ = "store_review_responses"

    response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review response identifier",
    )
    store_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("store_reviews.store_review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Store review being responded to",
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("sellers.seller_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Seller who wrote the response",
    )
    content: Mapped[str] = mapped_column(
        String(2000),
        nullable=False,
        comment="Response content",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="published",
        comment="Response publication status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the response was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Timestamp when the response was last updated",
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the response was logically deleted",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('published','hidden','deleted')",
            name="chk_store_review_response_status",
        ),
        UniqueConstraint(
            "store_review_id",
            name="uq_store_review_response_review",
        ),
        Index("ix_store_review_responses_review_id", "store_review_id"),
        Index("ix_store_review_responses_seller_id", "seller_id"),
        Index("ix_store_review_responses_status", "status"),
    )

    # Relationships
    store_review: Mapped["StoreReview"] = relationship(
        "StoreReview",
        back_populates="response",
        foreign_keys=[store_review_id],
    )
    seller: Mapped["Seller"] = relationship(
        "Seller",
        back_populates="store_review_responses",
        foreign_keys=[seller_id],
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReviewResponse(response_id={self.response_id}, "
            f"store_review_id={self.store_review_id}, "
            f"seller_id={self.seller_id}, "
            f"status={self.status})>"
        )


class ProductReviewReport(Base):
    """Report on a product review.

    One report per reporter per review (enforced by unique constraint).
    Self-reporting is prohibited at the service layer.
    """

    __tablename__ = "product_review_reports"

    report_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review report identifier",
    )
    product_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("product_reviews.review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Product review being reported",
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the report",
    )
    reason: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Report reason",
    )
    details: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Additional report details",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Report processing status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the report was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "reason IN ('offensive','spam','false_info','conflict_of_interest','irrelevant','other')",
            name="chk_product_review_report_reason",
        ),
        CheckConstraint(
            "status IN ('pending','accepted','rejected')",
            name="chk_product_review_report_status",
        ),
        UniqueConstraint(
            "product_review_id",
            "reporter_id",
            name="uq_product_review_report_review_reporter",
        ),
        Index("ix_product_review_reports_review_id", "product_review_id"),
        Index("ix_product_review_reports_reporter_id", "reporter_id"),
        Index("ix_product_review_reports_status", "status"),
    )

    # Relationships
    product_review: Mapped["ProductReview"] = relationship(
        "ProductReview",
        back_populates="reports",
        foreign_keys=[product_review_id],
    )
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="product_review_reports",
        foreign_keys=[reporter_id],
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReviewReport(report_id={self.report_id}, "
            f"product_review_id={self.product_review_id}, "
            f"reporter_id={self.reporter_id}, "
            f"status={self.status})>"
        )


class StoreReviewReport(Base):
    """Report on a store review.

    One report per reporter per review (enforced by unique constraint).
    Self-reporting is prohibited at the service layer.
    """

    __tablename__ = "store_review_reports"

    report_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review report identifier",
    )
    store_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("store_reviews.store_review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Store review being reported",
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the report",
    )
    reason: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Report reason",
    )
    details: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Additional report details",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Report processing status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the report was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "reason IN ('offensive','spam','false_info','conflict_of_interest','irrelevant','other')",
            name="chk_store_review_report_reason",
        ),
        CheckConstraint(
            "status IN ('pending','accepted','rejected')",
            name="chk_store_review_report_status",
        ),
        UniqueConstraint(
            "store_review_id",
            "reporter_id",
            name="uq_store_review_report_review_reporter",
        ),
        Index("ix_store_review_reports_review_id", "store_review_id"),
        Index("ix_store_review_reports_reporter_id", "reporter_id"),
        Index("ix_store_review_reports_status", "status"),
    )

    # Relationships
    store_review: Mapped["StoreReview"] = relationship(
        "StoreReview",
        back_populates="reports",
        foreign_keys=[store_review_id],
    )
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="store_review_reports",
        foreign_keys=[reporter_id],
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReviewReport(report_id={self.report_id}, "
            f"store_review_id={self.store_review_id}, "
            f"reporter_id={self.reporter_id}, "
            f"status={self.status})>"
        )


class ProductReviewResponseReport(Base):
    """Report on a seller response to a product review.

    One report per reporter per response (enforced by unique constraint).
    Self-reporting is prohibited at the service layer.
    """

    __tablename__ = "product_review_response_reports"

    report_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review response report identifier",
    )
    product_review_response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey(
            "product_review_responses.response_id", ondelete="CASCADE"
        ),
        nullable=False,
        index=True,
        comment="Product review response being reported",
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the report",
    )
    reason: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Report reason",
    )
    details: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Additional report details",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Report processing status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the report was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "reason IN ('offensive','spam','false_info','conflict_of_interest','irrelevant','other')",
            name="chk_product_review_response_report_reason",
        ),
        CheckConstraint(
            "status IN ('pending','accepted','rejected')",
            name="chk_product_review_response_report_status",
        ),
        UniqueConstraint(
            "product_review_response_id",
            "reporter_id",
            name="uq_product_review_response_report_response_reporter",
        ),
        Index(
            "ix_product_review_response_reports_response_id",
            "product_review_response_id",
        ),
        Index("ix_product_review_response_reports_reporter_id", "reporter_id"),
        Index(
            "ix_product_review_response_reports_status", "status"
        ),
    )

    # Relationships
    product_review_response: Mapped["ProductReviewResponse"] = relationship(
        "ProductReviewResponse",
        back_populates="reports",
        foreign_keys=[product_review_response_id],
    )
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="product_review_response_reports",
        foreign_keys=[reporter_id],
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReviewResponseReport(report_id={self.report_id}, "
            f"product_review_response_id={self.product_review_response_id}, "
            f"reporter_id={self.reporter_id}, "
            f"status={self.status})>"
        )


class StoreReviewResponseReport(Base):
    """Report on a seller response to a store review.

    One report per reporter per response (enforced by unique constraint).
    Self-reporting is prohibited at the service layer.
    """

    __tablename__ = "store_review_response_reports"

    report_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review response report identifier",
    )
    store_review_response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey(
            "store_review_responses.response_id", ondelete="CASCADE"
        ),
        nullable=False,
        index=True,
        comment="Store review response being reported",
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the report",
    )
    reason: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Report reason",
    )
    details: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Additional report details",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Report processing status",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the report was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "reason IN ('offensive','spam','false_info','conflict_of_interest','irrelevant','other')",
            name="chk_store_review_response_report_reason",
        ),
        CheckConstraint(
            "status IN ('pending','accepted','rejected')",
            name="chk_store_review_response_report_status",
        ),
        UniqueConstraint(
            "store_review_response_id",
            "reporter_id",
            name="uq_store_review_response_report_response_reporter",
        ),
        Index(
            "ix_store_review_response_reports_response_id",
            "store_review_response_id",
        ),
        Index("ix_store_review_response_reports_reporter_id", "reporter_id"),
        Index(
            "ix_store_review_response_reports_status", "status"
        ),
    )

    # Relationships
    store_review_response: Mapped["StoreReviewResponse"] = relationship(
        "StoreReviewResponse",
        back_populates="reports",
        foreign_keys=[store_review_response_id],
    )
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="store_review_response_reports",
        foreign_keys=[reporter_id],
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReviewResponseReport(report_id={self.report_id}, "
            f"store_review_response_id={self.store_review_response_id}, "
            f"reporter_id={self.reporter_id}, "
            f"status={self.status})>"
        )


class ProductReviewAppeal(Base):
    """Appeal on a product review.

    One appeal per review (enforced by unique constraint). Appeals
    require justification and must be reviewed by a different moderator
    than the original moderator. Appeal decisions are final.
    """

    __tablename__ = "product_review_appeals"

    appeal_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review appeal identifier",
    )
    product_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("product_reviews.review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Product review being appealed",
    )
    appellant_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the appeal",
    )
    justification: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        comment="Appeal justification",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Appeal processing status",
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Moderator who decided the appeal",
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the appeal was decided",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the appeal was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','upheld','overturned')",
            name="chk_product_review_appeal_status",
        ),
        UniqueConstraint(
            "product_review_id",
            name="uq_product_review_appeal_review",
        ),
        Index("ix_product_review_appeals_review_id", "product_review_id"),
        Index("ix_product_review_appeals_appellant_id", "appellant_id"),
        Index("ix_product_review_appeals_status", "status"),
        Index("ix_product_review_appeals_reviewed_by", "reviewed_by"),
    )

    # Relationships
    product_review: Mapped["ProductReview"] = relationship(
        "ProductReview",
        back_populates="appeals",
        foreign_keys=[product_review_id],
    )
    appellant: Mapped["User"] = relationship(
        "User",
        back_populates="product_review_appeals",
        foreign_keys=[appellant_id],
    )
    reviewed_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="product_review_appeals_decided",
        foreign_keys=[reviewed_by],
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReviewAppeal(appeal_id={self.appeal_id}, "
            f"product_review_id={self.product_review_id}, "
            f"appellant_id={self.appellant_id}, "
            f"status={self.status})>"
        )


class StoreReviewAppeal(Base):
    """Appeal on a store review.

    One appeal per review (enforced by unique constraint). Appeals
    require justification and must be reviewed by a different moderator
    than the original moderator. Appeal decisions are final.
    """

    __tablename__ = "store_review_appeals"

    appeal_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review appeal identifier",
    )
    store_review_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("store_reviews.store_review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Store review being appealed",
    )
    appellant_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the appeal",
    )
    justification: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        comment="Appeal justification",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Appeal processing status",
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Moderator who decided the appeal",
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the appeal was decided",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the appeal was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','upheld','overturned')",
            name="chk_store_review_appeal_status",
        ),
        UniqueConstraint(
            "store_review_id",
            name="uq_store_review_appeal_review",
        ),
        Index("ix_store_review_appeals_review_id", "store_review_id"),
        Index("ix_store_review_appeals_appellant_id", "appellant_id"),
        Index("ix_store_review_appeals_status", "status"),
        Index("ix_store_review_appeals_reviewed_by", "reviewed_by"),
    )

    # Relationships
    store_review: Mapped["StoreReview"] = relationship(
        "StoreReview",
        back_populates="appeals",
        foreign_keys=[store_review_id],
    )
    appellant: Mapped["User"] = relationship(
        "User",
        back_populates="store_review_appeals",
        foreign_keys=[appellant_id],
    )
    reviewed_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="store_review_appeals_decided",
        foreign_keys=[reviewed_by],
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReviewAppeal(appeal_id={self.appeal_id}, "
            f"store_review_id={self.store_review_id}, "
            f"appellant_id={self.appellant_id}, "
            f"status={self.status})>"
        )


class ProductReviewResponseAppeal(Base):
    """Appeal on a seller response to a product review.

    One appeal per response (enforced by unique constraint). Appeals
    require justification and must be reviewed by a different moderator
    than the original moderator. Appeal decisions are final.
    """

    __tablename__ = "product_review_response_appeals"

    appeal_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique product review response appeal identifier",
    )
    product_review_response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey(
            "product_review_responses.response_id", ondelete="CASCADE"
        ),
        nullable=False,
        index=True,
        comment="Product review response being appealed",
    )
    appellant_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the appeal",
    )
    justification: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        comment="Appeal justification",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Appeal processing status",
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Moderator who decided the appeal",
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the appeal was decided",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the appeal was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','upheld','overturned')",
            name="chk_product_review_response_appeal_status",
        ),
        UniqueConstraint(
            "product_review_response_id",
            name="uq_product_review_response_appeal_response",
        ),
        Index(
            "ix_product_review_response_appeals_response_id",
            "product_review_response_id",
        ),
        Index(
            "ix_product_review_response_appeals_appellant_id",
            "appellant_id",
        ),
        Index(
            "ix_product_review_response_appeals_status", "status"
        ),
        Index(
            "ix_product_review_response_appeals_reviewed_by", "reviewed_by"
        ),
    )

    # Relationships
    product_review_response: Mapped["ProductReviewResponse"] = relationship(
        "ProductReviewResponse",
        back_populates="appeals",
        foreign_keys=[product_review_response_id],
    )
    appellant: Mapped["User"] = relationship(
        "User",
        back_populates="product_review_response_appeals",
        foreign_keys=[appellant_id],
    )
    reviewed_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="product_review_response_appeals_decided",
        foreign_keys=[reviewed_by],
    )

    def __repr__(self) -> str:
        return (
            f"<ProductReviewResponseAppeal(appeal_id={self.appeal_id}, "
            f"product_review_response_id={self.product_review_response_id}, "
            f"appellant_id={self.appellant_id}, "
            f"status={self.status})>"
        )


class StoreReviewResponseAppeal(Base):
    """Appeal on a seller response to a store review.

    One appeal per response (enforced by unique constraint). Appeals
    require justification and must be reviewed by a different moderator
    than the original moderator. Appeal decisions are final.
    """

    __tablename__ = "store_review_response_appeals"

    appeal_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique store review response appeal identifier",
    )
    store_review_response_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey(
            "store_review_responses.response_id", ondelete="CASCADE"
        ),
        nullable=False,
        index=True,
        comment="Store review response being appealed",
    )
    appellant_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who filed the appeal",
    )
    justification: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
        comment="Appeal justification",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending",
        comment="Appeal processing status",
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Moderator who decided the appeal",
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the appeal was decided",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the appeal was created",
    )

    # Table-level constraints and indexes
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','upheld','overturned')",
            name="chk_store_review_response_appeal_status",
        ),
        UniqueConstraint(
            "store_review_response_id",
            name="uq_store_review_response_appeal_response",
        ),
        Index(
            "ix_store_review_response_appeals_response_id",
            "store_review_response_id",
        ),
        Index(
            "ix_store_review_response_appeals_appellant_id",
            "appellant_id",
        ),
        Index(
            "ix_store_review_response_appeals_status", "status"
        ),
        Index(
            "ix_store_review_response_appeals_reviewed_by", "reviewed_by"
        ),
    )

    # Relationships
    store_review_response: Mapped["StoreReviewResponse"] = relationship(
        "StoreReviewResponse",
        back_populates="appeals",
        foreign_keys=[store_review_response_id],
    )
    appellant: Mapped["User"] = relationship(
        "User",
        back_populates="store_review_response_appeals",
        foreign_keys=[appellant_id],
    )
    reviewed_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="store_review_response_appeals_decided",
        foreign_keys=[reviewed_by],
    )

    def __repr__(self) -> str:
        return (
            f"<StoreReviewResponseAppeal(appeal_id={self.appeal_id}, "
            f"store_review_response_id={self.store_review_response_id}, "
            f"appellant_id={self.appellant_id}, "
            f"status={self.status})>"
        )
