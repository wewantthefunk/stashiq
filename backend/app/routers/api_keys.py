from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api_keys import (
    api_key_display_prefix,
    generate_api_key_plaintext,
    hash_api_key,
)
from app.auth import AuthContext, get_auth_context, require_admin
from app.database import get_db
from app.models import ApiKey, User
from app.schemas import ApiKeyCreate, ApiKeyCreatedResponse, ApiKeyListEntry

router = APIRouter(prefix="/api/api-keys", tags=["api-keys"])


def _list_entry(row: ApiKey) -> ApiKeyListEntry:
    return ApiKeyListEntry(
        id=row.id,
        label=row.label,
        key_prefix=row.key_prefix,
        role=row.role,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
        last_used_at=row.last_used_at,
        created_by_email=row.created_by.username,
    )


@router.get("", response_model=list[ApiKeyListEntry])
def list_api_keys(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[AuthContext, Depends(require_admin)],
):
    rows = (
        db.query(ApiKey)
        .options(joinedload(ApiKey.created_by))
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [_list_entry(row) for row in rows]


@router.post(
    "", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED
)
def create_api_key(
    body: ApiKeyCreate,
    db: Annotated[Session, Depends(get_db)],
    ctx: Annotated[AuthContext, Depends(require_admin)],
):
    admin = ctx.user
    assert admin is not None

    plaintext = generate_api_key_plaintext()
    row = ApiKey(
        label=body.label.strip(),
        key_prefix=api_key_display_prefix(plaintext),
        key_hash=hash_api_key(plaintext),
        role=body.role,
        created_by_id=admin.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    db.refresh(row, attribute_names=["created_by"])

    entry = _list_entry(row)
    return ApiKeyCreatedResponse(**entry.model_dump(), token=plaintext)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[AuthContext, Depends(require_admin)],
):
    row = db.get(ApiKey, key_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="API key not found"
        )
    if row.revoked_at is not None:
        return
    row.revoked_at = datetime.utcnow()
    db.commit()


@router.get("/me", response_model=ApiKeyListEntry)
def current_api_key_profile(
    db: Annotated[Session, Depends(get_db)],
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
):
    if ctx.api_key is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated with a user session, not an API key",
        )
    row = (
        db.query(ApiKey)
        .options(joinedload(ApiKey.created_by))
        .filter(ApiKey.id == ctx.api_key.id)
        .first()
    )
    assert row is not None
    return _list_entry(row)
