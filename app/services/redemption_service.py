from datetime import datetime, timedelta
from typing import Tuple, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import User, Code, CodeBatch, PointsLedger, FailedAttempt, AuditLog
from app.config import settings
from app.services.code_service import hash_code


def check_lockout_status(db: Session, ip_address: str, user_id: Optional[int] = None) -> Tuple[bool, int]:
    """
    Check if the given IP address or user is temporarily locked out due to excessive failed attempts.
    Returns (is_locked, remaining_minutes).
    """
    cutoff_time = datetime.utcnow() - timedelta(minutes=settings.LOCKOUT_MINUTES)
    
    # Query failed attempts within the lockout window
    query = db.query(func.count(FailedAttempt.id)).filter(
        FailedAttempt.attempted_at >= cutoff_time
    )
    if user_id:
        query = query.filter((FailedAttempt.ip_address == ip_address) | (FailedAttempt.user_id == user_id))
    else:
        query = query.filter(FailedAttempt.ip_address == ip_address)
        
    failed_count = query.scalar() or 0

    if failed_count >= settings.MAX_FAILED_REDEMPTION_ATTEMPTS:
        # Find time of earliest failure in this active window to calculate remaining lockout
        earliest_in_window = db.query(FailedAttempt.attempted_at).filter(
            FailedAttempt.attempted_at >= cutoff_time
        )
        if user_id:
            earliest_in_window = earliest_in_window.filter(
                (FailedAttempt.ip_address == ip_address) | (FailedAttempt.user_id == user_id)
            )
        else:
            earliest_in_window = earliest_in_window.filter(FailedAttempt.ip_address == ip_address)
            
        earliest_time = earliest_in_window.order_by(FailedAttempt.attempted_at.asc()).first()
        if earliest_time and earliest_time[0]:
            elapsed_seconds = (datetime.utcnow() - earliest_time[0]).total_seconds()
            remaining_seconds = max(0, (settings.LOCKOUT_MINUTES * 60) - int(elapsed_seconds))
            remaining_minutes = max(1, (remaining_seconds + 59) // 60)
            return True, remaining_minutes
        return True, settings.LOCKOUT_MINUTES

    return False, 0


def check_daily_redemption_cap(db: Session, user_id: int) -> bool:
    """Check if the user has reached their daily redemption limit."""
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    count = db.query(func.count(Code.id)).filter(
        Code.redeemed_by_user_id == user_id,
        Code.redeemed_at >= today_start
    ).scalar() or 0
    return count >= settings.DAILY_REDEMPTION_CAP_PER_USER


def record_failed_attempt(db: Session, ip_address: str, user_id: Optional[int], raw_code: str):
    """Log a failed code redemption attempt for rate limiting and anomaly detection."""
    clean_prefix = raw_code.strip()[:6] if raw_code else "EMPTY"
    failed_record = FailedAttempt(
        ip_address=ip_address,
        user_id=user_id,
        attempted_code_prefix=clean_prefix,
        attempted_at=datetime.utcnow()
    )
    db.add(failed_record)
    db.commit()


def redeem_code_atomically(
    db: Session,
    user: User,
    raw_code: str,
    ip_address: str
) -> Dict[str, Any]:
    """
    Atomically redeem a code for a user with comprehensive fraud prevention:
    1. Account block status check
    2. Rate limiting & brute-force lockout check
    3. Daily redemption cap check
    4. Atomic SQL state transition from 'unused' -> 'redeemed'
    5. Double-entry points ledger update
    6. Audit trail generation
    """
    # 1. Check if user account is blocked
    if user.is_blocked:
        return {
            "success": False,
            "message": "Your account has been suspended by the factory administrator. Please contact support.",
            "status_code": 403
        }

    # 2. Check brute-force lockout
    is_locked, remaining_mins = check_lockout_status(db, ip_address, user.id)
    if is_locked:
        return {
            "success": False,
            "message": f"Too many failed redemption attempts. Security lockout active. Please try again in {remaining_mins} minute(s).",
            "status_code": 429
        }

    # 3. Check daily redemption cap
    if check_daily_redemption_cap(db, user.id):
        return {
            "success": False,
            "message": f"Daily limit reached. You can redeem a maximum of {settings.DAILY_REDEMPTION_CAP_PER_USER} codes per day.",
            "status_code": 400
        }

    # Normalize code and compute hash
    c_hash = hash_code(raw_code)
    now = datetime.utcnow()

    # 4. Atomic Database Update (Guarantees race-condition immunity)
    # Only updates the row if code_hash matches AND status is currently 'unused'
    affected_rows = db.query(Code).filter(
        Code.code_hash == c_hash,
        Code.status == "unused"
    ).update({
        "status": "redeemed",
        "redeemed_by_user_id": user.id,
        "redeemed_at": now
    }, synchronize_session=False)

    if affected_rows == 0:
        # Investigate the failure reason to provide clear feedback and log potential fraud
        existing_code = db.query(Code).filter(Code.code_hash == c_hash).first()
        record_failed_attempt(db, ip_address, user.id, raw_code)

        if not existing_code:
            return {
                "success": False,
                "message": "Invalid code. Please check the code printed inside your product box and try again.",
                "status_code": 400
            }
        elif existing_code.status == "redeemed":
            return {
                "success": False,
                "message": "This code has already been redeemed and cannot be used again.",
                "status_code": 400
            }
        elif existing_code.status == "voided":
            return {
                "success": False,
                "message": "This code has been voided by the factory administrator.",
                "status_code": 400
            }
        else:
            return {
                "success": False,
                "message": "Unable to redeem this code at this time.",
                "status_code": 400
            }

    # 5. Success Path: Retrieve the redeemed code and associated batch
    redeemed_code = db.query(Code).filter(Code.code_hash == c_hash).first()
    batch = db.query(CodeBatch).filter(CodeBatch.id == redeemed_code.batch_id).first()

    points_to_award = batch.points_value if batch else 100
    if batch:
        batch.redeemed_count += 1

    # Update user balance and append to double-entry ledger
    user.points_balance += points_to_award

    ledger_entry = PointsLedger(
        user_id=user.id,
        delta=points_to_award,
        reason="code_redemption",
        reference_id=f"code:{redeemed_code.id}",
        created_at=now
    )
    db.add(ledger_entry)

    # Immutable Audit Log entry
    audit_entry = AuditLog(
        user_id=user.id,
        action="CODE_REDEEM",
        details_json=f'{{"code_id": {redeemed_code.id}, "code_suffix": "{redeemed_code.code_suffix}", "batch_id": {batch.id if batch else None}, "points_awarded": {points_to_award}}}',
        ip_address=ip_address,
        created_at=now
    )
    db.add(audit_entry)

    db.commit()
    db.refresh(user)

    return {
        "success": True,
        "message": f"Success! You earned {points_to_award} points.",
        "points_awarded": points_to_award,
        "new_balance": user.points_balance,
        "product_name": batch.product_name if batch else "Product Box",
        "batch_number": batch.batch_number if batch else "",
        "status_code": 200
    }
