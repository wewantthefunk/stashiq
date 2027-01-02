from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_auth_context
from app.database import get_db
from app.log_views import inventory_log_row_to_view, query_log_rows
from app.schemas import InventoryLogView

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=list[InventoryLogView])
def list_logs(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[AuthContext, Depends(get_auth_context)],
    bin_id: Annotated[str | None, Query()] = None,
    user_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(le=500)] = 100,
):
    rows = query_log_rows(db, bin_id=bin_id, user_id=user_id, limit=limit)
    return [
        inventory_log_row_to_view(
            log, username, api_key_label, item_name, bin_name, action_name
        )
        for log, username, api_key_label, item_name, bin_name, action_name in rows
    ]
