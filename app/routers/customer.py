from pathlib import Path
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Reward, RewardClaim, PointsLedger
from app.routers.auth import require_authenticated_user
from app.services.redemption_service import redeem_code_atomically
from app.services.catalog_service import list_active_rewards, claim_reward

router = APIRouter(prefix="/customer", tags=["Customer Portal"])
_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


@router.get("/dashboard", response_class=HTMLResponse)
async def customer_dashboard(
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    # Fetch recent ledger entries
    recent_transactions = (
        db.query(PointsLedger)
        .filter(PointsLedger.user_id == user.id)
        .order_by(PointsLedger.created_at.desc())
        .limit(5)
        .all()
    )

    # Fetch recent claims
    recent_claims = (
        db.query(RewardClaim)
        .filter(RewardClaim.user_id == user.id)
        .order_by(RewardClaim.created_at.desc())
        .limit(5)
        .all()
    )

    featured_rewards = list_active_rewards(db)[:3]

    return templates.TemplateResponse("customer/dashboard.html", {
        "request": request,
        "user": user,
        "recent_transactions": recent_transactions,
        "recent_claims": recent_claims,
        "featured_rewards": featured_rewards
    })


@router.get("/redeem", response_class=HTMLResponse)
async def redeem_page(
    request: Request,
    code: str = "",
    user: User = Depends(require_authenticated_user)
):
    return templates.TemplateResponse("customer/redeem.html", {
        "request": request,
        "user": user,
        "prefilled_code": code,
        "result": None
    })


@router.post("/redeem", response_class=HTMLResponse)
async def process_redemption(
    request: Request,
    code: str = Form(...),
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    result = redeem_code_atomically(
        db=db,
        user=user,
        raw_code=code,
        ip_address=client_ip
    )
    # Refresh user to reflect points balance change
    db.refresh(user)

    return templates.TemplateResponse("customer/redeem.html", {
        "request": request,
        "user": user,
        "prefilled_code": code if not result["success"] else "",
        "result": result
    })


@router.get("/catalog", response_class=HTMLResponse)
async def rewards_catalog(
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    rewards = list_active_rewards(db)
    return templates.TemplateResponse("customer/catalog.html", {
        "request": request,
        "user": user,
        "rewards": rewards,
        "claim_result": None
    })


@router.post("/claim/{reward_id}", response_class=HTMLResponse)
async def claim_reward_endpoint(
    reward_id: int,
    request: Request,
    shipping_address: str = Form(None),
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    result = claim_reward(
        db=db,
        user=user,
        reward_id=reward_id,
        shipping_address=shipping_address,
        ip_address=client_ip
    )
    rewards = list_active_rewards(db)
    db.refresh(user)

    return templates.TemplateResponse("customer/catalog.html", {
        "request": request,
        "user": user,
        "rewards": rewards,
        "claim_result": result
    })


@router.get("/history", response_class=HTMLResponse)
async def customer_history(
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db)
):
    ledger = (
        db.query(PointsLedger)
        .filter(PointsLedger.user_id == user.id)
        .order_by(PointsLedger.created_at.desc())
        .all()
    )
    claims = (
        db.query(RewardClaim)
        .filter(RewardClaim.user_id == user.id)
        .order_by(RewardClaim.created_at.desc())
        .all()
    )

    return templates.TemplateResponse("customer/history.html", {
        "request": request,
        "user": user,
        "ledger": ledger,
        "claims": claims
    })
