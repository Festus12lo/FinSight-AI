from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.finance import Account, User
from app.schemas.finance import (
    AuthTokenResponse,
    DemoLoginRequest,
    UserLogin,
    UserProfileUpdate,
    UserRead,
    UserRegister,
)
from app.services.seeder import DEMO_USERS, ensure_categories, seed_user_portfolio

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=201)
def register(payload: UserRegister, db: Session = Depends(get_db)) -> AuthTokenResponse:
    existing = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    ensure_categories(db)
    user = User(
        name=payload.name.strip(),
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        persona_type=payload.persona_type,
        monthly_income_target=payload.monthly_income_target,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Create a starter primary account so newly registered users can log transactions immediately
    starter = Account(
        user_id=user.id,
        name="Primary Bank / UPI Wallet",
        account_type="checking",
        institution="UPI / Savings Bank",
        currency="INR",
        balance=round(payload.monthly_income_target, 2),
    )
    db.add(starter)
    db.commit()

    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)) -> AuthTokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/demo-login", response_model=AuthTokenResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    meta = DEMO_USERS[payload.profile]
    user = db.scalar(select(User).where(User.email == meta["email"]))
    if not user:
        user = User(
            name=meta["name"],
            email=meta["email"],
            password_hash=hash_password("demo1234"),
            persona_type=payload.profile,
            monthly_income_target=meta["monthly_income_target"],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    seed_user_portfolio(db, user, payload.profile, force=False)

    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.patch("/me", response_model=UserRead)
def update_me(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserRead:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.persona_type is not None:
        current_user.persona_type = payload.persona_type
    if payload.monthly_income_target is not None:
        current_user.monthly_income_target = payload.monthly_income_target
    db.commit()
    db.refresh(current_user)
    return UserRead.model_validate(current_user)
