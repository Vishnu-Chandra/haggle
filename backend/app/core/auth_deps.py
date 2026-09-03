from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.order import Order
from app.models.user import User


def get_current_user(
    authorization: str | None = Header(None),
    db: Session = Depends(get_db)
) -> User | None:
    """
    Extracts Bearer token, validates signature/expiration, and loads the active User.
    In production mode or when REQUIRE_AUTH=True, missing token raises HTTP 401.
    """
    if not authorization:
        if settings.ENVIRONMENT == "production" or settings.REQUIRE_AUTH:
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        return None

    parts = authorization.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header scheme. Use 'Bearer <token>'"
        )

    token = parts[1]
    try:
        payload = decode_access_token(token)
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token"
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid token payload: missing subject"
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=401,
            detail="User account not found"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User account is inactive"
        )

    return user


def require_authenticated_user(
    current_user: User | None = Depends(get_current_user)
) -> User:
    """
    Guarantees an authenticated User is present.
    """
    if current_user is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )
    return current_user


def require_commerce_admin(
    current_user: User = Depends(require_authenticated_user)
) -> User:
    """
    Requires the current user to be a COMMERCE_ADMIN.
    """
    if current_user.role != "COMMERCE_ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Commerce administrator role required"
        )
    return current_user


def require_commerce_access(
    commerce_id: str,
    current_user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> User | None:
    """
    Enforces multi-tenant Commerce-level isolation:
    - User must be COMMERCE_ADMIN
    - user.commerce_id must match requested commerce_id
    - In production, unauthenticated requests are rejected with 401.
    """
    if current_user is None:
        if settings.ENVIRONMENT == "production" or settings.REQUIRE_AUTH:
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        return None

    if current_user.role != "COMMERCE_ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Insufficient privileges for commerce administration"
        )

    if current_user.commerce_id != commerce_id:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Cannot access another commerce"
        )

    return current_user


def require_merchant_access(
    merchant_id: str,
    current_user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> User | None:
    """
    Enforces multi-tenant Merchant-level isolation:
    - COMMERCE_ADMIN: can access any merchant belonging to user.commerce_id.
    - MERCHANT_USER: can only access their assigned merchant (user.merchant_id == merchant_id).
    - CUSTOMER: denied (403).
    - In production, unauthenticated requests are rejected with 401.
    """
    if current_user is None:
        if settings.ENVIRONMENT == "production" or settings.REQUIRE_AUTH:
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        return None

    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    if current_user.role == "COMMERCE_ADMIN":
        if merchant.commerce_id != current_user.commerce_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Merchant belongs to a different commerce"
            )
        return current_user

    elif current_user.role == "MERCHANT_USER":
        if current_user.merchant_id != merchant.id or merchant.commerce_id != current_user.commerce_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Cannot access another merchant"
            )
        return current_user

    else:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Customer role cannot access merchant management"
        )


def require_order_access(
    order_id: str,
    current_user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Order:
    """
    Enforces resource-level authorization on Orders (anti-IDOR):
    - CUSTOMER: order.customer_id must match current_user.id.
    - MERCHANT_USER: order.merchant_id must match current_user.merchant_id.
    - COMMERCE_ADMIN: order's merchant must belong to current_user.commerce_id.
    """
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if current_user is None:
        if settings.ENVIRONMENT == "production" or settings.REQUIRE_AUTH:
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        return order

    if current_user.role == "CUSTOMER":
        if order.customer_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Cannot access another customer's order"
            )
    elif current_user.role == "MERCHANT_USER":
        if order.merchant_id != current_user.merchant_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Cannot access an order belonging to another merchant"
            )
    elif current_user.role == "COMMERCE_ADMIN":
        if order.merchant and order.merchant.commerce_id != current_user.commerce_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: Cannot access an order from another commerce"
            )

    return order
