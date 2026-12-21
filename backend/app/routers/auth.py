from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    MessageResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.audit import record_access_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _authenticate_user(
    db: Session,
    identifier: str,
    password: str,
    request: Request | None = None,
) -> User:
    cleaned = identifier.strip()
    user = db.scalar(
        select(User).where(
            or_(User.username == cleaned, User.email == cleaned.lower())
        )
    )
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        record_access_log(
            db,
            action="unauthorized_access",
            status="denied",
            user_id=user.user_id,
            request=request,
            details="Blocked account attempted login",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is blocked. Contact an administrator.",
        )
    return user


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> User:
    """Register a new user with an Argon2id-hashed password."""
    existing = db.scalar(
        select(User).where(
            or_(User.username == payload.username, User.email == payload.email)
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate with username or email and return a JWT access token."""
    settings = get_settings()
    user = _authenticate_user(db, payload.identifier, payload.password, request=request)
    token = create_access_token(subject=user.user_id, role=user.role)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.post("/token")
def oauth2_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """OAuth2 password flow token endpoint (used by Swagger UI Authorize)."""
    user = _authenticate_user(db, form_data.username, form_data.password, request=request)
    token = create_access_token(subject=user.user_id, role=user.role)
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile."""
    return current_user


@router.post("/logout", response_model=MessageResponse)
def logout(_current_user: User = Depends(get_current_user)) -> MessageResponse:
    """Acknowledge logout for stateless JWT clients."""
    return MessageResponse(message="Logged out successfully. Discard your client access token.")
