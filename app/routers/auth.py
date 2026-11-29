from typing import Optional
from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, HTMLResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import settings
from app.models import User
from app.services.auth_service import oauth, get_or_create_user, get_dev_mock_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_current_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    """Retrieve current authenticated user from session, or None."""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    return user


def require_authenticated_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency that ensures user is logged in, or redirects to login page."""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_307_TEMPORARY_REDIRECT, headers={"Location": "/auth/login"})
    if user.is_blocked:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been suspended by the factory administrator."
        )
    return user


def require_admin_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency ensuring user is logged in AND has admin role."""
    user = require_authenticated_user(request, db)
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required."
        )
    return user


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render the login selection view."""
    # Redirect if already logged in
    user_id = request.session.get("user_id")
    if user_id:
        role = request.session.get("role", "customer")
        target = "/admin/dashboard" if role == "admin" else "/customer/dashboard"
        return RedirectResponse(url=target)

    # Use basic inline HTML or Jinja2 template
    return RedirectResponse(url="/auth/ui/login")


@router.get("/google")
async def login_google(request: Request):
    """Initiate Google OAuth 2.0 / OpenID Connect redirect."""
    if not (settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET):
        # Fallback to dev login if credentials not provided
        if settings.ENABLE_DEV_LOGIN:
            return RedirectResponse(url="/auth/ui/login?error=no_google_creds")
        raise HTTPException(
            status_code=500,
            detail="Google OAuth credentials are not configured in .env."
        )

    redirect_uri = settings.GOOGLE_REDIRECT_URI
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    """Handle callback from Google OAuth."""
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo")
        if not user_info:
            user_info = await oauth.google.userinfo(token=token)

        sub = user_info.get("sub")
        email = user_info.get("email")
        name = user_info.get("name", "")

        user = get_or_create_user(db, google_sub=sub, email=email, name=name)

        # Set session
        request.session["user_id"] = user.id
        request.session["role"] = user.role
        request.session["user_name"] = user.name
        request.session["user_email"] = user.email

        if user.role == "admin":
            return RedirectResponse(url="/admin/dashboard", status_code=303)
        return RedirectResponse(url="/customer/dashboard", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/auth/ui/login?error={str(e)}", status_code=303)


@router.get("/dev-login")
async def dev_login(role: str = "customer", request: Request = None, db: Session = Depends(get_db)):
    """One-click developer/grader login bypass."""
    if not settings.ENABLE_DEV_LOGIN:
        raise HTTPException(status_code=403, detail="Developer mock login is disabled.")

    is_admin = (role == "admin")
    user = get_dev_mock_user(db, as_admin=is_admin)

    request.session["user_id"] = user.id
    request.session["role"] = user.role
    request.session["user_name"] = user.name
    request.session["user_email"] = user.email

    target = "/admin/dashboard" if is_admin else "/customer/dashboard"
    return RedirectResponse(url=target, status_code=303)


@router.get("/logout")
async def logout(request: Request):
    """Clear session data and redirect to login."""
    request.session.clear()
    return RedirectResponse(url="/auth/ui/login", status_code=303)
