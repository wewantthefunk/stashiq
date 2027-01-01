from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.email import send_password_reset_email, smtp_configured
from app.invites import find_user_by_invite, invite_url, issue_password_link
from app.models import User
from app.schemas import (
    AcceptInviteRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    InviteVerifyResponse,
    Token,
    UserCreate,
    UserRead,
)

_FORGOT_PASSWORD_MESSAGE = (
    "If an account exists for that email, we sent a link to set a new password."
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _normalize_email(email: str) -> str:
    return email.strip().lower()


@router.get("/me", response_model=UserRead)
def read_current_user(
    user: Annotated[User, Depends(get_current_user)],
):
    return UserRead.from_user(user)


@router.get("/invite", response_model=InviteVerifyResponse)
def verify_invite(
    token: Annotated[str, Query(min_length=10)],
    db: Annotated[Session, Depends(get_db)],
):
    user = find_user_by_invite(db, token)
    if user is None:
        return InviteVerifyResponse(email="", valid=False)
    return InviteVerifyResponse(email=user.username, valid=True)


@router.post("/invite/accept", response_model=Token)
def accept_invite(
    body: AcceptInviteRequest,
    db: Annotated[Session, Depends(get_db)],
):
    user = find_user_by_invite(db, body.token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite link is invalid or expired",
        )
    user.password_hash = hash_password(body.password)
    user.password_set = True
    user.invite_token = None
    user.invite_token_expires = None
    db.commit()
    token = create_access_token(
        user_id=user.id, username=user.username, role=user.role
    )
    return Token(access_token=token)


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register_user(
    body: UserCreate,
    db: Annotated[Session, Depends(get_db)],
):
    """Bootstrap only: create the very first admin on an empty install.

    Once any user exists this route is closed; add people under Admin → Users.
    (It is public, so leaving it open would let anyone create an admin.)
    """
    from pydantic import EmailStr, TypeAdapter

    if db.query(User.id).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration is closed. Ask an admin to invite you.",
        )

    try:
        email = _normalize_email(str(TypeAdapter(EmailStr).validate_python(body.username)))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid email address is required",
        )
    existing = db.query(User).filter(User.username == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    user = User(
        username=email,
        password_hash=hash_password(body.password),
        role=body.role,
        password_set=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(
        user_id=user.id, username=user.username, role=user.role
    )
    return Token(access_token=token)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: ChangePasswordRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if not user.password_set:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complete your invite before changing your password",
        )
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password",
        )
    user.password_hash = hash_password(body.new_password)
    # A reset link sent earlier must not outlive the password it was meant to replace.
    user.invite_token = None
    user.invite_token_expires = None
    db.commit()


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(
    body: ForgotPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
):
    email = _normalize_email(str(body.email))
    user = db.query(User).filter(User.username == email).first()
    # Anyone can submit this form, so it must never change a password or, when no
    # email can be sent, replace a link an admin has already shared.
    if user is None or not smtp_configured():
        return ForgotPasswordResponse(message=_FORGOT_PASSWORD_MESSAGE)

    token = issue_password_link(user)
    db.commit()
    link = invite_url(token)
    send_password_reset_email(to_email=email, reset_url=link)
    return ForgotPasswordResponse(message=_FORGOT_PASSWORD_MESSAGE)


@router.post("/login", response_model=Token)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
):
    email = _normalize_email(form.username)
    user = db.query(User).filter(User.username == email).first()
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.password_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Set your password using the invite link sent to your email",
        )
    token = create_access_token(
        user_id=user.id, username=user.username, role=user.role
    )
    return Token(access_token=token)
