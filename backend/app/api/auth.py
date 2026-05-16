"""Authentication endpoints: register firm, login, refresh."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import (
    hash_password, verify_password, create_access_token,
    create_refresh_token, decode_token,
)
from app.core.config import get_settings
from app.models import AppUser, Firm
from app.schemas import FirmCreate, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/register-firm", response_model=UserOut, status_code=201)
def register_firm(payload: FirmCreate, db: Session = Depends(get_db)):
    """Bootstrap a new firm + first admin user. Used during onboarding only.
    In production, gate this behind an invitation token."""
    if db.query(AppUser).filter(AppUser.email == payload.admin_email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    firm = Firm(name=payload.name, firm_pan=payload.firm_pan)
    db.add(firm)
    db.flush()

    admin = AppUser(
        firm_id=firm.id,
        email=payload.admin_email,
        password_hash=hash_password(payload.admin_password),
        full_name=payload.admin_full_name,
        role="firm_admin",
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.email == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    access = create_access_token(str(user.id), str(user.firm_id), user.role)
    refresh = create_refresh_token(str(user.id), str(user.firm_id))
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(refresh_token: str, db: Session = Depends(get_db)):
    try:
        payload = decode_token(refresh_token)
    except ValueError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(e))
    if payload.get("type") != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong token type")

    user = db.query(AppUser).filter(AppUser.id == payload["sub"], AppUser.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")

    access = create_access_token(str(user.id), str(user.firm_id), user.role)
    new_refresh = create_refresh_token(str(user.id), str(user.firm_id))
    return TokenResponse(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserOut.model_validate(user),
    )
