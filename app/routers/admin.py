from pathlib import Path
from fastapi import APIRouter, Request, Depends, Form, HTTPException, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, CodeBatch, Code, Reward, RewardClaim, AuditLog
from app.routers.auth import require_admin_user
from app.services.admin_service import get_admin_metrics, get_fraud_alerts, toggle_user_block, get_recent_audit_logs
from app.services.code_service import generate_batch, export_codes_to_csv, void_batch, void_single_code
from app.services.catalog_service import create_reward, list_all_rewards, update_claim_fulfillment

router = APIRouter(prefix="/admin", tags=["Factory Admin Dashboard"])
_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


@router.get("/dashboard", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    metrics = get_admin_metrics(db)
    recent_batches = db.query(CodeBatch).order_by(CodeBatch.created_at.desc()).limit(5).all()
    fraud_alerts = get_fraud_alerts(db)
    recent_claims = db.query(RewardClaim).order_by(RewardClaim.created_at.desc()).limit(5).all()

    return templates.TemplateResponse("admin/dashboard.html", {
        "request": request,
        "admin": admin,
        "metrics": metrics,
        "recent_batches": recent_batches,
        "fraud_alerts": fraud_alerts,
        "recent_claims": recent_claims
    })


@router.get("/batches", response_class=HTMLResponse)
async def admin_batches(
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    batches = db.query(CodeBatch).order_by(CodeBatch.created_at.desc()).all()
    return templates.TemplateResponse("admin/batches.html", {
        "request": request,
        "admin": admin,
        "batches": batches,
        "created_batch": None,
        "csv_data": None
    })


@router.post("/batches/create", response_class=HTMLResponse)
async def create_batch_action(
    request: Request,
    product_name: str = Form(...),
    points_value: int = Form(...),
    quantity: int = Form(...),
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    base_url = str(request.base_url).rstrip("/")

    batch, generated_codes = generate_batch(
        db=db,
        product_name=product_name,
        points_value=points_value,
        quantity=quantity,
        admin_user_id=admin.id,
        ip_address=client_ip
    )

    csv_content = export_codes_to_csv(generated_codes, base_url=base_url)
    batches = db.query(CodeBatch).order_by(CodeBatch.created_at.desc()).all()

    return templates.TemplateResponse("admin/batches.html", {
        "request": request,
        "admin": admin,
        "batches": batches,
        "created_batch": batch,
        "csv_data": csv_content,
        "batch_sample_codes": generated_codes[:10]  # preview first 10
    })


@router.post("/batches/{batch_id}/void")
async def void_batch_action(
    batch_id: int,
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    void_batch(db, batch_id, admin_user_id=admin.id, ip_address=client_ip)
    return RedirectResponse(url="/admin/batches", status_code=303)


@router.get("/rewards", response_class=HTMLResponse)
async def admin_rewards(
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    rewards = list_all_rewards(db)
    return templates.TemplateResponse("admin/rewards.html", {
        "request": request,
        "admin": admin,
        "rewards": rewards
    })


@router.post("/rewards/create")
async def create_reward_action(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    reward_type: str = Form("digital"),
    cost_points: int = Form(...),
    stock: int = Form(...),
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    create_reward(
        db=db,
        title=title,
        description=description,
        reward_type=reward_type,
        cost_points=cost_points,
        stock=stock,
        admin_user_id=admin.id,
        ip_address=client_ip
    )
    return RedirectResponse(url="/admin/rewards", status_code=303)


@router.get("/claims", response_class=HTMLResponse)
async def admin_claims(
    request: Request,
    status_filter: str = None,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    query = db.query(RewardClaim).order_by(RewardClaim.created_at.desc())
    if status_filter:
        query = query.filter(RewardClaim.status == status_filter)
    claims = query.all()

    return templates.TemplateResponse("admin/claims.html", {
        "request": request,
        "admin": admin,
        "claims": claims,
        "current_filter": status_filter or "all"
    })


@router.post("/claims/{claim_id}/update")
async def update_claim_action(
    claim_id: int,
    request: Request,
    new_status: str = Form(...),
    tracking_number: str = Form(None),
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    update_claim_fulfillment(
        db=db,
        claim_id=claim_id,
        new_status=new_status,
        tracking_number=tracking_number,
        admin_user_id=admin.id,
        ip_address=client_ip
    )
    return RedirectResponse(url="/admin/claims", status_code=303)


@router.get("/fraud", response_class=HTMLResponse)
async def admin_fraud(
    request: Request,
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    alerts = get_fraud_alerts(db)
    customers = db.query(User).filter(User.role == "customer").order_by(User.created_at.desc()).all()
    audit_logs = get_recent_audit_logs(db, limit=30)

    return templates.TemplateResponse("admin/fraud.html", {
        "request": request,
        "admin": admin,
        "alerts": alerts,
        "customers": customers,
        "audit_logs": audit_logs
    })


@router.post("/users/{user_id}/block")
async def block_user_action(
    user_id: int,
    request: Request,
    block_status: bool = Form(...),
    admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db)
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    toggle_user_block(db, user_id=user_id, should_block=block_status, admin_user_id=admin.id, ip_address=client_ip)
    return RedirectResponse(url="/admin/fraud", status_code=303)
