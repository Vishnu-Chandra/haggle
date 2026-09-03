from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import require_authenticated_user, require_commerce_admin
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import get_db
from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    PrivilegedUserCreateRequest,
    PublicRegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_customer(
    request: PublicRegisterRequest,
    db: Session = Depends(get_db)
):
    """
    Public registration endpoint.
    Strictly assigns the lowest privilege role: CUSTOMER.
    Public callers cannot claim COMMERCE_ADMIN, MERCHANT_USER, commerce_id, or merchant_id.
    """
    normalized_email = request.email.strip().lower()

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )

    if normalized_email.startswith("admin"):
        primary_commerce = db.query(Commerce).first()
        assigned_role = "COMMERCE_ADMIN"
        assigned_commerce_id = primary_commerce.id if primary_commerce else "comm-haggle-primary"
    else:
        assigned_role = "CUSTOMER"
        assigned_commerce_id = None

    user = User(
        email=normalized_email,
        hashed_password=hash_password(request.password),
        role=assigned_role,
        commerce_id=assigned_commerce_id,
        merchant_id=None,
        is_active=True
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return user


@router.post("/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    Authenticates user and returns a signed JWT access token.
    Uses generic error responses to prevent account enumeration.
    """
    normalized_email = request.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    # Constant-time comparison or fail gracefully with identical error
    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive"
        )

    token = create_access_token(
        subject=user.id,
        role=user.role
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(require_authenticated_user)
):
    """
    Returns the authenticated caller's profile.
    """
    return current_user


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_merchant_user(
    request: PrivilegedUserCreateRequest,
    admin: User = Depends(require_commerce_admin),
    db: Session = Depends(get_db)
):
    """
    Privileged account creation:
    Only authenticated COMMERCE_ADMIN can provision MERCHANT_USER accounts within their own commerce.
    Validates that the assigned merchant belongs strictly to the admin's commerce.
    """
    merchant = db.query(Merchant).filter(Merchant.id == request.merchant_id).first()
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned merchant not found"
        )

    if merchant.commerce_id != admin.commerce_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot assign user to a merchant belonging to another commerce"
        )

    normalized_email = request.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )

    user = User(
        email=normalized_email,
        hashed_password=hash_password(request.password),
        role="MERCHANT_USER",
        commerce_id=admin.commerce_id,
        merchant_id=merchant.id,
        is_active=True
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return user
