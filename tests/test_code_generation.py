import pytest
from app.services.code_service import (
    generate_single_raw_code,
    hash_code,
    generate_batch,
    export_codes_to_csv,
    void_batch,
    CODE_ALPHABET
)
from app.models import CodeBatch, Code


def test_code_format_and_entropy():
    code = generate_single_raw_code()
    parts = code.split("-")
    assert len(parts) == 3
    for part in parts:
        assert len(part) == 4
        for char in part:
            assert char in CODE_ALPHABET
            # Confirm no ambiguous characters
            assert char not in ["0", "O", "1", "I"]


def test_hash_code_normalization():
    raw1 = "ABCD-EFGH-JKLM"
    raw2 = "abcd efgh jklm"
    raw3 = "  abcdefghjklm  "
    h1 = hash_code(raw1)
    h2 = hash_code(raw2)
    h3 = hash_code(raw3)
    assert h1 == h2 == h3
    assert len(h1) == 64  # SHA-256 hex length


def test_batch_generation(db, sample_admin):
    batch, codes_data = generate_batch(
        db=db,
        product_name="Turbo Widget",
        points_value=150,
        quantity=5,
        admin_user_id=sample_admin.id,
        ip_address="127.0.0.1"
    )

    assert batch.id is not None
    assert batch.product_name == "Turbo Widget"
    assert batch.points_value == 150
    assert batch.total_codes == 5
    assert len(codes_data) == 5

    # Check database persistence: hashes stored, not raw codes
    db_codes = db.query(Code).filter(Code.batch_id == batch.id).all()
    assert len(db_codes) == 5
    for c in db_codes:
        assert c.status == "unused"
        assert len(c.code_hash) == 64
        # Verify raw code is NOT stored as code_hash
        assert "-" not in c.code_hash


def test_csv_export(db, sample_admin):
    batch, codes_data = generate_batch(
        db=db,
        product_name="Eco Box",
        points_value=80,
        quantity=3,
        admin_user_id=sample_admin.id
    )
    csv_text = export_codes_to_csv(codes_data, base_url="http://localhost:8000")
    lines = csv_text.strip().split("\r\n" if "\r\n" in csv_text else "\n")
    assert len(lines) == 4  # Header + 3 code rows
    assert "Product Name,Batch Number,Points Value,Secret Code,Direct Redemption Link" in lines[0]
    assert "Eco Box" in lines[1]


def test_void_batch(db, sample_admin):
    batch, _ = generate_batch(
        db=db,
        product_name="Defective Box",
        points_value=50,
        quantity=3,
        admin_user_id=sample_admin.id
    )
    success = void_batch(db, batch.id, admin_user_id=sample_admin.id)
    assert success is True

    # Check all codes marked voided
    voided_codes = db.query(Code).filter(Code.batch_id == batch.id, Code.status == "voided").all()
    assert len(voided_codes) == 3
