from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.schemas import (
    CodeRedeemRequest, CodeRedeemResponse,
    BatchCreate, BatchOut,
    RewardClaimRequest, RewardClaimOut,
    AdminMetricsOut
)
from app.routers.auth import require_authenticated_user, require_admin_user
from app.services.redemption_service import redeem_code_atomically
from app.services.code_service import generate_batch
from app.services.catalog_service import claim_reward
from app.services.admin_service import get_admin_metrics

router = APIRouter(prefix="/api", tags=["REST APIs"])


@router.post("/redeem", response_model=CodeRedeemResponse)
async def api_redeem_code(
    payload: CodeRedeemRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    """Programmatic API endpoint to redeem a physical product code."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    result = redeem_code_atomically(
        db=db,
        user=user,
        raw_code=payload.code,
        ip_address=client_ip
    )
    if not result["success"]:
        raise HTTPException(
            status_code=result.get("status_code", 400),
            detail=result["message"]
        )

    return CodeRedeemResponse(
        success=True,
        message=result["message"],
        points_awarded=result["points_awarded"],
        new_balance=result["new_balance"],
        product_name=result.get("product_name"),
        batch_number=result.get("batch_number")
    )


@router.post("/batches/generate")
async def api_generate_batch(
    payload: BatchCreate,
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    """Admin API endpoint to generate code batches."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    batch, codes = generate_batch(
        db=db,
        product_name=payload.product_name,
        points_value=payload.points_value,
        quantity=payload.quantity,
        admin_user_id=admin.id,
        ip_address=client_ip
    )
    return {
        "batch_id": batch.id,
        "batch_number": batch.batch_number,
        "product_name": batch.product_name,
        "points_value": batch.points_value,
        "total_codes": batch.total_codes,
        "generated_codes_count": len(codes),
        "codes": codes
    }


@router.post("/rewards/claim")
async def api_claim_reward(
    payload: RewardClaimRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    """Customer API endpoint to claim rewards."""
    client_ip = request.client.host if request.client else "127.0.0.1"
    result = claim_reward(
        db=db,
        user=user,
        reward_id=payload.reward_id,
        shipping_address=payload.shipping_address,
        ip_address=client_ip
    )
    if not result["success"]:
        raise HTTPException(
            status_code=result.get("status_code", 400),
            detail=result["message"]
        )
    return result


@router.get("/metrics", response_model=AdminMetricsOut)
async def api_admin_metrics(
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    """Admin API endpoint for real-time factory analytics."""
    return get_admin_metrics(db)
