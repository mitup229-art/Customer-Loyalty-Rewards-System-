import pytest
import concurrent.futures
from tests.conftest import TestingSessionLocal, test_engine
from app.database import Base
from app.models import User, CodeBatch, Code
from app.services.code_service import generate_batch
from app.services.redemption_service import redeem_code_atomically


def test_concurrent_double_redemption_race():
    """
    Stress test verifying race-condition immunity:
    Launches 10 simultaneous threads attempting to redeem the EXACT same valid single-use code.
    Guarantees:
      - Strictly 1 thread succeeds (status_code 200).
      - Exactly 9 threads are rejected.
      - The customer's balance is incremented only once.
    """
    # Ensure tables exist on test_engine
    Base.metadata.create_all(bind=test_engine)

    # Create isolated DB session to set up the test data
    setup_db = TestingSessionLocal()
    try:
        user = User(
            google_sub="concurrent-race-test-user-001",
            email="concurrent.test@example.com",
            name="Race Tester",
            role="customer",
            points_balance=0,
            is_blocked=False
        )
        setup_db.add(user)
        setup_db.commit()
        setup_db.refresh(user)
        user_id = user.id

        batch, codes_data = generate_batch(
            db=setup_db,
            product_name="Concurrent Box Series",
            points_value=250,
            quantity=1
        )
        target_code = codes_data[0]["code"]
    finally:
        setup_db.close()

    def attempt_redemption(worker_id: int):
        thread_db = TestingSessionLocal()
        try:
            worker_user = thread_db.query(User).filter(User.id == user_id).first()
            result = redeem_code_atomically(
                db=thread_db,
                user=worker_user,
                raw_code=target_code,
                ip_address=f"10.0.0.{worker_id}"
            )
            return result
        finally:
            thread_db.close()

    # Launch 10 threads concurrently
    num_threads = 10
    with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(attempt_redemption, i) for i in range(num_threads)]
        results = [f.result() for f in futures]

    successes = [r for r in results if r["success"] is True]
    failures = [r for r in results if r["success"] is False]

    # Verification: Strictly one winner, nine losers
    assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)}"
    assert len(failures) == num_threads - 1, f"Expected {num_threads - 1} failures, got {len(failures)}"

    # Check final user points balance
    verify_db = TestingSessionLocal()
    try:
        final_user = verify_db.query(User).filter(User.id == user_id).first()
        assert final_user.points_balance == 250, f"Expected 250 points, found {final_user.points_balance}"
    finally:
        verify_db.close()
