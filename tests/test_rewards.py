import pytest
from app.services.catalog_service import create_reward, claim_reward, update_claim_fulfillment
from app.models import Reward, RewardClaim, PointsLedger


def test_create_and_claim_digital_reward(db, sample_customer):
    sample_customer.points_balance = 300
    db.commit()

    reward = create_reward(
        db=db,
        title="Test ₹100 Coupon",
        description="Instant promo voucher",
        reward_type="digital",
        cost_points=100,
        stock=5
    )

    result = claim_reward(
        db=db,
        user=sample_customer,
        reward_id=reward.id,
        ip_address="127.0.0.1"
    )

    assert result["success"] is True
    assert result["digital_code"].startswith("PROMO-")
    assert result["status"] == "fulfilled"
    assert result["new_balance"] == 200

    # Verify stock decremented
    db.refresh(reward)
    assert reward.stock == 4


def test_physical_reward_requires_address(db, sample_customer):
    sample_customer.points_balance = 500
    db.commit()

    reward = create_reward(
        db=db,
        title="Factory Beanie",
        description="Physical warm hat",
        reward_type="physical",
        cost_points=200,
        stock=3
    )

    # Claim without address should fail
    fail_res = claim_reward(db, sample_customer, reward.id, shipping_address="", ip_address="127.0.0.1")
    assert fail_res["success"] is False
    assert "delivery address is required" in fail_res["message"]

    # Claim with address succeeds
    ok_res = claim_reward(db, sample_customer, reward.id, shipping_address="123 Industrial Rd, Suite 4", ip_address="127.0.0.1")
    assert ok_res["success"] is True
    assert ok_res["status"] == "pending"


def test_insufficient_points_rejected(db, sample_customer):
    sample_customer.points_balance = 50
    db.commit()

    reward = create_reward(db, "Expensive Jacket", "", "physical", cost_points=400, stock=2)
    res = claim_reward(db, sample_customer, reward.id, shipping_address="Test Address")
    assert res["success"] is False
    assert "Insufficient points" in res["message"]


def test_claim_cancellation_refund(db, sample_customer):
    sample_customer.points_balance = 300
    db.commit()

    reward = create_reward(db, "Special Widget", "", "physical", cost_points=150, stock=1)
    claim_res = claim_reward(db, sample_customer, reward.id, shipping_address="Factory Yard")
    claim_id = claim_res["claim_id"]

    db.refresh(sample_customer)
    assert sample_customer.points_balance == 150
    db.refresh(reward)
    assert reward.stock == 0

    # Admin cancels claim
    update_res = update_claim_fulfillment(db, claim_id, new_status="cancelled")
    assert update_res["success"] is True

    # User points should be refunded and stock returned
    db.refresh(sample_customer)
    assert sample_customer.points_balance == 300
    db.refresh(reward)
    assert reward.stock == 1
