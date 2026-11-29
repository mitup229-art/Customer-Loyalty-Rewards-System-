import pytest
from app.services.code_service import generate_batch, void_batch
from app.services.redemption_service import redeem_code_atomically
from app.models import Code, PointsLedger


def test_successful_redemption(db, sample_customer):
    batch, codes_data = generate_batch(
        db=db,
        product_name="Power Unit",
        points_value=200,
        quantity=1
    )
    raw_code = codes_data[0]["code"]

    res = redeem_code_atomically(
        db=db,
        user=sample_customer,
        raw_code=raw_code,
        ip_address="192.168.1.100"
    )

    assert res["success"] is True
    assert res["points_awarded"] == 200
    assert res["new_balance"] == 200

    # Verify user points balance in DB
    db.refresh(sample_customer)
    assert sample_customer.points_balance == 200

    # Verify points ledger entry created
    ledger = db.query(PointsLedger).filter(PointsLedger.user_id == sample_customer.id).first()
    assert ledger is not None
    assert ledger.delta == 200
    assert ledger.reason == "code_redemption"


def test_double_redemption_prevented(db, sample_customer):
    batch, codes_data = generate_batch(
        db=db,
        product_name="Power Unit",
        points_value=100,
        quantity=1
    )
    raw_code = codes_data[0]["code"]

    # First attempt succeeds
    res1 = redeem_code_atomically(db, sample_customer, raw_code, "192.168.1.100")
    assert res1["success"] is True

    # Second attempt with same code must fail
    res2 = redeem_code_atomically(db, sample_customer, raw_code, "192.168.1.100")
    assert res2["success"] is False
    assert "already been redeemed" in res2["message"]

    # Balance should only have credited once
    db.refresh(sample_customer)
    assert sample_customer.points_balance == 100


def test_invalid_code(db, sample_customer):
    res = redeem_code_atomically(db, sample_customer, "FAKE-CODE-9999", "192.168.1.100")
    assert res["success"] is False
    assert "Invalid code" in res["message"]


def test_voided_code_redemption(db, sample_customer, sample_admin):
    batch, codes_data = generate_batch(db, "Old Batch", 100, 1)
    raw_code = codes_data[0]["code"]

    # Void the batch
    void_batch(db, batch.id, admin_user_id=sample_admin.id)

    res = redeem_code_atomically(db, sample_customer, raw_code, "192.168.1.100")
    assert res["success"] is False
    assert "voided" in res["message"]
