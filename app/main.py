from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.database import engine, Base, SessionLocal
from app.models import Reward, CodeBatch, Code
from app.routers import auth, customer, admin, api
from app.services.code_service import generate_batch


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup & shutdown events: auto-create database tables and seed demo data."""
    Base.metadata.create_all(bind=engine)

    # Seed initial demo rewards and a starter box batch if fresh database
    db = SessionLocal()
    try:
        reward_count = db.query(Reward).count()
        if reward_count == 0:
            rewards_to_seed = [
                Reward(
                    title="₹100 Digital Discount Voucher",
                    description="Redeem immediately for an online ₹100 promotional code applicable at checkout.",
                    reward_type="digital",
                    cost_points=100,
                    stock=50,
                    is_active=True
                ),
                Reward(
                    title="₹250 Digital Store Gift Card",
                    description="Instant ₹250 gift card valid on all factory store merchandise.",
                    reward_type="digital",
                    cost_points=250,
                    stock=25,
                    is_active=True
                ),
                Reward(
                    title="Official Factory Heavy-Duty Tool Bag",
                    description="Rugged water-resistant tool bag manufactured directly in our physical plant.",
                    reward_type="physical",
                    cost_points=400,
                    stock=10,
                    is_active=True
                ),
                Reward(
                    title="Premium Factory Branded Work Hoodie",
                    description="Comfortable fleece-lined hoodie available in unisex sizes. Shipped directly from factory floor.",
                    reward_type="physical",
                    cost_points=500,
                    stock=8,
                    is_active=True
                )
            ]
            db.add_all(rewards_to_seed)
            db.commit()

        # Seed an initial demo batch if no batches exist
        batch_count = db.query(CodeBatch).count()
        if batch_count == 0:
            generate_batch(
                db=db,
                product_name="Pro Precision Box Edition",
                points_value=100,
                quantity=10,
                admin_user_id=None,
                ip_address="127.0.0.1"
            )
    finally:
        db.close()

    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Customer Loyalty Rewards System with atomic single-use redemption, high-entropy cryptographic code hashing, and factory owner management.",
    version="1.0.0",
    lifespan=lifespan
)

# Enable secure session middleware
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie="loyalty_session",
    max_age=14 * 24 * 3600,  # 14 days
    same_site="lax"
)

# Templates
templates = Jinja2Templates(directory="app/templates")

# Register Routers
app.include_router(auth.router)
app.include_router(customer.router)
app.include_router(admin.router)
app.include_router(api.router)


@app.get("/auth/ui/login", response_class=HTMLResponse)
async def login_ui(request: Request):
    """Direct route for login UI template."""
    return templates.TemplateResponse("auth/login.html", {"request": request})


@app.get("/")
async def root(request: Request):
    """Home router redirecting users based on current authentication state and role."""
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/auth/ui/login")

    role = request.session.get("role", "customer")
    if role == "admin":
        return RedirectResponse(url="/admin/dashboard")
    return RedirectResponse(url="/customer/dashboard")
