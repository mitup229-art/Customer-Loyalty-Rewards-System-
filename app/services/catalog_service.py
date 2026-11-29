import secrets
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from app.models import Reward, RewardClaim, User, PointsLedger, AuditLog


def list_active_rewards(db: Session) -> List[Reward]:
    """Retrieve all currently active rewards available to customers."""
    return db.query(Reward).filter(Reward.is_active == True).order_by(Reward.cost_points.asc()).all()


def list_all_rewards(db: Session) -> List[Reward]:
    """Retrieve all rewards including inactive ones for the factory admin."""
    return db.query(Reward).order_by(Reward.created_at.desc()).all()


def create_reward(
    db: Session,
    title: str,
    description: str,
    reward_type: str,
    cost_points: int,
    stock: int,
    admin_user_id: int = None,
    ip_address: str = None
) -> Reward:
    """Create a new reward item in the catalog."""
    reward = Reward(
        title=title,
        description=description,
        reward_type=reward_type,
        cost_points=cost_points,
        stock=stock,
        is_active=True
    )
    db.add(reward)
    db.commit()
    db.refresh(reward)

    audit = AuditLog(
        user_id=admin_user_id,
        action="REWARD_CREATE",
        details_json=f'{{"reward_id": {reward.id}, "title": "{reward.title}", "cost": {reward.cost_points}, "stock": {reward.stock}}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    return reward


def claim_reward(
    db: Session,
    user: User,
    reward_id: int,
    shipping_address: Optional[str] = None,
    ip_address: str = None
) -> Dict[str, Any]:
    """
    Process a customer's reward redemption claim:
    - Verifies sufficient points balance and stock
    - Deducts points atomically and updates the points ledger
    - If digital: generates instant discount code and fulfills immediately
    - If physical: records shipping details and marks as pending fulfillment
    """
    if user.is_blocked:
        return {
            "success": False,
            "message": "Your account is suspended. Reward claims are disabled.",
            "status_code": 403
        }

    reward = db.query(Reward).filter(Reward.id == reward_id).first()
    if not reward or not reward.is_active:
        return {
            "success": False,
            "message": "Selected reward is currently unavailable.",
            "status_code": 404
        }

    if reward.stock <= 0:
        return {
            "success": False,
            "message": f"Sorry, '{reward.title}' is currently out of stock.",
            "status_code": 400
        }

    if user.points_balance < reward.cost_points:
        return {
            "success": False,
            "message": f"Insufficient points. You have {user.points_balance} points, but this reward requires {reward.cost_points} points.",
            "status_code": 400
        }

    if reward.reward_type == "physical" and (not shipping_address or not shipping_address.strip()):
        return {
            "success": False,
            "message": "A delivery address is required for physical merchandise rewards.",
            "status_code": 400
        }

    now = datetime.utcnow()

    # Deduct stock and points atomically
    reward.stock -= 1
    user.points_balance -= reward.cost_points

    # Generate instant voucher code if digital
    digital_code = None
    initial_status = "pending"
    if reward.reward_type == "digital":
        rand_token = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
        digital_code = f"PROMO-{rand_token[:4]}-{rand_token[4:]}"
        initial_status = "fulfilled"

    # Create claim record
    claim = RewardClaim(
        user_id=user.id,
        reward_id=reward.id,
        points_spent=reward.cost_points,
        status=initial_status,
        shipping_address=shipping_address.strip() if shipping_address else None,
        digital_code=digital_code,
        created_at=now,
        updated_at=now
    )
    db.add(claim)
    db.flush()

    # Create double-entry ledger deduction
    ledger = PointsLedger(
        user_id=user.id,
        delta=-reward.cost_points,
        reason="reward_claim",
        reference_id=f"claim:{claim.id}",
        created_at=now
    )
    db.add(ledger)

    # Audit log
    audit = AuditLog(
        user_id=user.id,
        action="REWARD_CLAIM",
        details_json=f'{{"claim_id": {claim.id}, "reward_id": {reward.id}, "reward_title": "{reward.title}", "points_spent": {reward.cost_points}}}',
        ip_address=ip_address,
        created_at=now
    )
    db.add(audit)

    db.commit()
    db.refresh(claim)
    db.refresh(user)

    return {
        "success": True,
        "message": f"Successfully claimed '{reward.title}'!" + (f" Your digital code is: {digital_code}" if digital_code else " Your physical order is pending shipment."),
        "claim_id": claim.id,
        "reward_title": reward.title,
        "digital_code": digital_code,
        "status": claim.status,
        "new_balance": user.points_balance,
        "status_code": 200
    }


def update_claim_fulfillment(
    db: Session,
    claim_id: int,
    new_status: str,
    tracking_number: Optional[str] = None,
    admin_user_id: int = None,
    ip_address: str = None
) -> Dict[str, Any]:
    """Admin updates fulfillment status: shipped, fulfilled, or cancelled (with refund)."""
    claim = db.query(RewardClaim).filter(RewardClaim.id == claim_id).first()
    if not claim:
        return {"success": False, "message": "Claim not found", "status_code": 404}

    old_status = claim.status
    claim.status = new_status
    if tracking_number:
        claim.tracking_number = tracking_number
    claim.updated_at = datetime.utcnow()

    # If cancelling, refund points to user and return stock to reward
    if new_status == "cancelled" and old_status != "cancelled":
        user = db.query(User).filter(User.id == claim.user_id).first()
        reward = db.query(Reward).filter(Reward.id == claim.reward_id).first()
        if user and reward:
            user.points_balance += claim.points_spent
            reward.stock += 1
            # Add refund ledger entry
            db.add(PointsLedger(
                user_id=user.id,
                delta=claim.points_spent,
                reason="reward_refund",
                reference_id=f"refund_claim:{claim.id}",
                created_at=datetime.utcnow()
            ))

    safe_tracking = tracking_number or ""
    audit = AuditLog(
        user_id=admin_user_id,
        action="CLAIM_UPDATE",
        details_json=f'{{"claim_id": {claim.id}, "old_status": "{old_status}", "new_status": "{new_status}", "tracking": "{safe_tracking}"}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    return {"success": True, "message": f"Claim #{claim.id} updated to {new_status}."}
