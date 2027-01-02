import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.api_keys import API_KEY_PREFIX, hash_api_key
from app.database import get_db
from app.models import ApiKey, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

JWT_SECRET = os.getenv("JWT_SECRET", "dev-change-me-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 8

# API key roles. "viewer" keys are read-only: they may only make GET/HEAD
# requests and can never change inventory, the catalog, locations or users.
API_KEY_ROLES = ("admin", "operator", "viewer")
VIEWER_ROLE = "viewer"
READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class AuthContext:
    role: str
    user: User | None = None
    api_key: ApiKey | None = None

    @property
    def actor_name(self) -> str:
        if self.user is not None:
            return self.user.username
        if self.api_key is not None:
            return f"API key · {self.api_key.label}"
        return "unknown"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(*, user_id: UUID, username: str, role: str) -> str:
    expire = datetime.utcnow() + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _load_user_from_jwt(token: str, db: Session) -> User | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            return None
    except JWTError:
        return None
    return db.get(User, UUID(user_id))


def _load_api_key(token: str, db: Session) -> ApiKey | None:
    if not token.startswith(API_KEY_PREFIX):
        return None
    digest = hash_api_key(token)
    row = db.query(ApiKey).filter(ApiKey.key_hash == digest).first()
    if row is None or row.revoked_at is not None:
        return None
    row.last_used_at = datetime.utcnow()
    db.commit()
    return row


def get_auth_context(
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthContext:
    if token.startswith(API_KEY_PREFIX):
        api_key = _load_api_key(token, db)
        if api_key is None:
            raise _credentials_exception()
        if api_key.role == VIEWER_ROLE and request.method not in READ_ONLY_METHODS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Read-only API key: changes are not allowed",
            )
        return AuthContext(role=api_key.role, api_key=api_key)

    user = _load_user_from_jwt(token, db)
    if user is None:
        raise _credentials_exception()
    return AuthContext(role=user.role, user=user)


def get_current_user(
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
) -> User:
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint requires a signed-in user account",
        )
    return ctx.user


def require_admin(
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
) -> AuthContext:
    if ctx.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return ctx
