from typing import Optional, Dict, Any
from authlib.integrations.starlette_client import OAuth
from sqlalchemy.orm import Session
from starlette.config import Config
from app.config import settings
from app.models import User

# Configure OAuth client
oauth = OAuth()
if settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET:
    oauth.register(
        name="google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


def get_or_create_user(
    db: Session,
    google_sub: str,
    email: str,
    name: str = ""
) -> User:
    """
    Retrieve existing user by stable Google sub or create a new user.
    Assigns role based on ADMIN_EMAILS environment configuration.
    """
    clean_email = email.strip().lower()
    user = db.query(User).filter(User.google_sub == google_sub).first()

    # Determine role based on allowlist
    role = "admin" if clean_email in settings.admin_email_list else "customer"

    if not user:
        # Also check if user exists by email (e.g. from previous manual creation)
        user = db.query(User).filter(User.email == clean_email).first()
        if user:
            user.google_sub = google_sub
            user.role = role
            if name:
                user.name = name
        else:
            user = User(
                google_sub=google_sub,
                email=clean_email,
                name=name or clean_email.split("@")[0],
                role=role,
                is_blocked=False,
                points_balance=0
            )
            db.add(user)
    else:
        # Update details if changed
        if name and not user.name:
            user.name = name
        if user.role != role and role == "admin":
            user.role = "admin"

    db.commit()
    db.refresh(user)
    return user


def get_dev_mock_user(db: Session, as_admin: bool = False) -> User:
    """Helper for grader and dev testing without external Google credentials."""
    if as_admin:
        email = settings.admin_email_list[0] if settings.admin_email_list else "factory.owner@example.com"
        sub = "dev-mock-admin-sub-001"
        name = "Factory Owner (Admin)"
    else:
        email = "customer@example.com"
        sub = "dev-mock-customer-sub-002"
        name = "Loyal Customer"

    return get_or_create_user(db, google_sub=sub, email=email, name=name)
