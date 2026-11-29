from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Index
)
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    google_sub = Column(String(255), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False, default="")
    role = Column(String(50), nullable=False, default="customer")  # customer | admin
    is_blocked = Column(Boolean, nullable=False, default=False)
    points_balance = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    redeemed_codes = relationship("Code", back_populates="redeemed_by_user")
    ledger_entries = relationship("PointsLedger", back_populates="user")
    reward_claims = relationship("RewardClaim", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")


class CodeBatch(Base):
    __tablename__ = "code_batches"

    id = Column(Integer, primary_key=True, index=True)
    batch_number = Column(String(64), unique=True, index=True, nullable=False)
    product_name = Column(String(255), nullable=False)
    points_value = Column(Integer, nullable=False)
    total_codes = Column(Integer, nullable=False)
    redeemed_count = Column(Integer, nullable=False, default=0)
    status = Column(String(50), nullable=False, default="active")  # active | voided
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    codes = relationship("Code", back_populates="batch", cascade="all, delete-orphan")


class Code(Base):
    __tablename__ = "codes"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("code_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash = Column(String(64), unique=True, index=True, nullable=False)
    code_suffix = Column(String(10), nullable=False)  # Last 4 characters for verification display
    status = Column(String(50), nullable=False, default="unused", index=True)  # unused | redeemed | voided
    redeemed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    redeemed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    batch = relationship("CodeBatch", back_populates="codes")
    redeemed_by_user = relationship("User", back_populates="redeemed_codes")

    __table_args__ = (
        Index("idx_codes_hash_status", "code_hash", "status"),
    )


class PointsLedger(Base):
    __tablename__ = "points_ledger"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    delta = Column(Integer, nullable=False)  # positive for earn, negative for spend
    reason = Column(String(100), nullable=False)  # code_redemption, reward_claim, admin_adjustment
    reference_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", back_populates="ledger_entries")


class Reward(Base):
    __tablename__ = "rewards"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    reward_type = Column(String(50), nullable=False, default="digital")  # digital | physical
    cost_points = Column(Integer, nullable=False)
    stock = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    claims = relationship("RewardClaim", back_populates="reward")


class RewardClaim(Base):
    __tablename__ = "reward_claims"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    reward_id = Column(Integer, ForeignKey("rewards.id"), nullable=False, index=True)
    points_spent = Column(Integer, nullable=False)
    status = Column(String(50), nullable=False, default="pending")  # pending | shipped | fulfilled | cancelled
    shipping_address = Column(Text, nullable=True)
    digital_code = Column(String(100), nullable=True)
    tracking_number = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", back_populates="reward_claims")
    reward = relationship("Reward", back_populates="claims")


class FailedAttempt(Base):
    __tablename__ = "failed_attempts"

    id = Column(Integer, primary_key=True, index=True)
    ip_address = Column(String(100), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    attempted_code_prefix = Column(String(20), nullable=False)
    attempted_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    details_json = Column(Text, nullable=False)
    ip_address = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    user = relationship("User", back_populates="audit_logs")
