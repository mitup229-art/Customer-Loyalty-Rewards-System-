import pytest
from app.services.redemption_service import redeem_code_atomically, check_lockout_status
from app.services.code_service import generate_batch
from app.config import settings


def test_brute_force_lockout(db, sample_customer):
    client_ip = "198.51.100.42"

    # Generate 1 valid code for testing after failures
    batch, codes = generate_batch(db, "Target Product", 100, 1)
    valid_code = codes[0]["code"]

    # Trigger 5 failed attempts with bogus codes
    for i in range(settings.MAX_FAILED_REDEMPTION_ATTEMPTS):
        res = redeem_code_atomically(db, sample_customer, f"WRONG-CODE-{i}", client_ip)
        assert res["success"] is False
        assert "Invalid code" in res["message"]

    # Verify lockout status is now active
    is_locked, remaining_mins = check_lockout_status(db, client_ip, sample_customer.id)
    assert is_locked is True
    assert remaining_mins > 0

    # Even providing a VALID code should now be blocked by the rate limiter
    blocked_res = redeem_code_atomically(db, sample_customer, valid_code, client_ip)
    assert blocked_res["success"] is False
    assert "Too many failed redemption attempts" in blocked_res["message"]
    assert blocked_res["status_code"] == 429
