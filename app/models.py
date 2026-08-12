from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    DateTime,
    JSON,
    Text,
    UniqueConstraint,
)

from app.database import Base
from app.utils import utcnow


class Click(Base):
    __tablename__ = "clicks"

    id = Column(Integer, primary_key=True)

    # Клик уникален по clid.
    # Повторные клики с тем же clid считаются артефактом и игнорируются.
    clid = Column(String, nullable=False, unique=True, index=True)

    ad_id = Column(Integer, nullable=False)
    click_spend = Column(Numeric(18, 6), nullable=False)
    click_ts = Column(DateTime(timezone=True), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True)

    clid = Column(String, nullable=False, index=True)
    payout = Column(Numeric(18, 6), nullable=False)
    payment_ts = Column(DateTime(timezone=True), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    # Покупка уникальна по паре clid + ts.
    __table_args__ = (
        UniqueConstraint(
            "clid",
            "payment_ts",
            name="uq_payments_clid_payment_ts",
        ),
    )


class Outbox(Base):
    __tablename__ = "outbox"

    id = Column(Integer, primary_key=True)

    # Одна покупка должна быть отправлена один раз.
    payment_id = Column(Integer, nullable=False, unique=True)

    payload = Column(JSON, nullable=False)

    status = Column(String, nullable=False, default="pending", index=True)
    attempts = Column(Integer, nullable=False, default=0)

    last_error = Column(Text, nullable=True)

    next_retry_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        index=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )