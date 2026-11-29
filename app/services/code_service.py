import csv
import io
import secrets
import hashlib
from datetime import datetime
from typing import List, Tuple, Dict, Any
from sqlalchemy.orm import Session
from app.models import CodeBatch, Code, AuditLog

# Unambiguous Base32 character set (excluding 0, O, 1, I to prevent user scanning/typing mistakes)
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_CHUNK_LEN = 4
CODE_CHUNKS = 3  # Total 12 chars -> e.g. WX9K-87TQ-2M4V


def generate_single_raw_code() -> str:
    """Generate a single cryptographically secure 12-char code with hyphens."""
    chunks = [
        "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_CHUNK_LEN))
        for _ in range(CODE_CHUNKS)
    ]
    return "-".join(chunks)


def hash_code(raw_code: str) -> str:
    """Normalize and hash the raw code with SHA-256."""
    normalized = raw_code.strip().replace("-", "").replace(" ", "").upper()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def generate_batch(
    db: Session,
    product_name: str,
    points_value: int,
    quantity: int,
    admin_user_id: int = None,
    ip_address: str = None
) -> Tuple[CodeBatch, List[Dict[str, str]]]:
    """
    Generate a new batch of unique codes, save their SHA-256 hashes to the DB,
    and return the batch record along with the plaintext codes (for CSV printing export).
    """
    batch_suffix = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
    batch_number = f"BATCH-{datetime.utcnow().strftime('%Y%m%d')}-{batch_suffix}"

    batch = CodeBatch(
        batch_number=batch_number,
        product_name=product_name,
        points_value=points_value,
        total_codes=quantity,
        redeemed_count=0,
        status="active"
    )
    db.add(batch)
    db.flush()  # Obtain batch.id

    generated_codes_data: List[Dict[str, str]] = []
    seen_hashes = set()
    code_entities: List[Code] = []

    for _ in range(quantity):
        while True:
            raw_code = generate_single_raw_code()
            c_hash = hash_code(raw_code)
            if c_hash not in seen_hashes:
                seen_hashes.add(c_hash)
                break

        # Save only hash and last 4 characters for safe display
        suffix = raw_code.replace("-", "")[-4:]
        code_entity = Code(
            batch_id=batch.id,
            code_hash=c_hash,
            code_suffix=suffix,
            status="unused"
        )
        code_entities.append(code_entity)
        generated_codes_data.append({
            "product_name": product_name,
            "batch_number": batch_number,
            "points_value": str(points_value),
            "code": raw_code,
            "code_suffix": suffix
        })

    # Bulk insert all code entities
    db.bulk_save_objects(code_entities)

    # Log audit event
    audit = AuditLog(
        user_id=admin_user_id,
        action="BATCH_GENERATE",
        details_json=f'{{"batch_id": {batch.id}, "batch_number": "{batch_number}", "quantity": {quantity}, "product": "{product_name}", "points": {points_value}}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    db.refresh(batch)

    return batch, generated_codes_data


def export_codes_to_csv(codes_data: List[Dict[str, str]], base_url: str = "") -> str:
    """Generate CSV string containing raw codes and verification URLs for the factory printer."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Product Name", "Batch Number", "Points Value", "Secret Code", "Direct Redemption Link"])

    for item in codes_data:
        direct_link = f"{base_url}/customer/redeem?code={item['code']}" if base_url else ""
        writer.writerow([
            item["product_name"],
            item["batch_number"],
            item["points_value"],
            item["code"],
            direct_link
        ])

    return output.getvalue()


def void_batch(db: Session, batch_id: int, admin_user_id: int = None, ip_address: str = None) -> bool:
    """Void all unused codes in an entire batch."""
    batch = db.query(CodeBatch).filter(CodeBatch.id == batch_id).first()
    if not batch:
        return False

    batch.status = "voided"
    # Mark all remaining unused codes in this batch as voided
    db.query(Code).filter(
        Code.batch_id == batch_id,
        Code.status == "unused"
    ).update({"status": "voided"}, synchronize_session=False)

    audit = AuditLog(
        user_id=admin_user_id,
        action="BATCH_VOID",
        details_json=f'{{"batch_id": {batch.id}, "batch_number": "{batch.batch_number}"}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    return True


def void_single_code(db: Session, code_id: int, admin_user_id: int = None, ip_address: str = None) -> bool:
    """Void a single specific code."""
    code = db.query(Code).filter(Code.id == code_id).first()
    if not code or code.status != "unused":
        return False

    code.status = "voided"
    audit = AuditLog(
        user_id=admin_user_id,
        action="CODE_VOID",
        details_json=f'{{"code_id": {code.id}, "code_suffix": "{code.code_suffix}", "batch_id": {code.batch_id}}}',
        ip_address=ip_address
    )
    db.add(audit)
    db.commit()
    return True
