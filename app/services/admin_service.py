from datetime import datetime, timedelta
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import User, CodeBatch, Code, RewardClaim, PointsLedger, FailedAttempt, AuditLog
from app.config import settings


def get_admin_metrics(db: Session) -> Dict[str, Any]:
    """Calculate aggregate business and loyalty metrics for the factory owner dashboard."""
    total_customers = db.query(func.count(User.id)).filter(User.role == "customer").scalar() or 0
    total_batches = db.query(func.count(CodeBatch.id)).scalar() or 0
    total_codes_generated = db.query(func.count(Code.id)).scalar() or 0
    total_codes_redeemed = db.query(func.count(Code.id)).filter(Code.status == "redeemed").scalar() or 0

    redemption_rate = (
        round((total_codes_redeemed / total_codes_generated) * 100, 1)
        if total_codes_generated > 0 else 0.0
    )

    total_points_awarded = db.query(func.sum(PointsLedger.delta)).filter(PointsLedger.delta > 0).scalar() or 0
    total_points_redeemed = abs(db.query(func.sum(PointsLedger.delta)).filter(PointsLedger.delta < 0).scalar() or 0)

    total_claims = db.query(func.count(RewardClaim.id)).scalar() or 0
    pending_claims = db.query(func.count(RewardClaim.id)).filter(RewardClaim.status == "pending").scalar() or 0

    return {
        "total_customers": total_customers,
        "total_batches": total_batches,
        "total_codes_generated": total_codes_generated,
        "total_codes_redeemed": total_codes_redeemed,
        "redemption_rate_percent": redemption_rate,
        "total_points_awarded": total_points_awarded,
        "total_points_redeemed": total_points_redeemed,
        "total_reward_claims": total_claims,
        "pending_physical_claims": pending_claims
    }


def get_fraud_alerts(db: Session) -> List[Dict[str, Any]]:
    """Identify IPs and users exhibiting suspicious failure activity or currently locked out."""
    cutoff_24h = datetime.utcnow() - timedelta(hours=24)
    cutoff_lockout = datetime.utcnow() - timedelta(minutes=settings.LOCKOUT_MINUTES)

    # Group failed attempts by IP in the last 24h
    failures_by_ip = db.query(
        FailedAttempt.ip_address,
        func.count(FailedAttempt.id).label("failed_count"),
        func.max(FailedAttempt.attempted_at).label("last_attempt")
    ).filter(
        FailedAttempt.attempted_at >= cutoff_24h
    ).group_by(FailedAttempt.ip_address).order_by(func.count(FailedAttempt.id).desc()).limit(20).all()

    alerts = []
    for row in failures_by_ip:
        # Check if currently locked out
        active_recent_count = db.query(func.count(FailedAttempt.id)).filter(
            FailedAttempt.ip_address == row.ip_address,
            FailedAttempt.attempted_at >= cutoff_lockout
        ).scalar() or 0
        
        is_locked = active_recent_count >= settings.MAX_FAILED_REDEMPTION_ATTEMPTS

        alerts.append({
            "ip_address": row.ip_address,
            "failed_count_24h": row.failed_count,
            "last_attempt_at": row.last_attempt,
            "is_currently_locked": is_locked
        })

    return alerts


def toggle_user_block(
    db: Session,
    user_id: int,
    should_block: bool,
    admin_user_id: int = None,
    ip_address: str = None
) -> bool:
    """Block or unblock a customer account flagged for fraudulent behavior."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False

    user.is_blocked = should_block
    audit = AuditLog(
        user_id=admin_user_id,
        action="USER_BLOCK" if should_block else "USER_UNBLOCK",
        details_json=f'{{"target_user_id": {user.id}, "target_email": "{user.email}", "blocked": {should_block}}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    return True


def get_recent_audit_logs(db: Session, limit: int = 50) -> List[AuditLog]:
    """Fetch immutable audit records."""
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
