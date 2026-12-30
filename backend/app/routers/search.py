from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext, get_auth_context
from app.database import get_db
from app.item_search import find_matching_items, search_hit_sort_key, search_tokens
from app.models import Bin, BinContent
from app.schemas import ItemBinSearchHit

router = APIRouter(prefix="/api/search", tags=["search"])

MIN_QUERY_LEN = 2


@router.get("/items", response_model=list[ItemBinSearchHit])
def search_items_in_bins(
    q: Annotated[str, Query(min_length=1)],
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[AuthContext, Depends(get_auth_context)],
    location_id: str | None = None,
):
    term = q.strip()
    if len(term) < MIN_QUERY_LEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Search term must be at least {MIN_QUERY_LEN} characters",
        )

    tokens = search_tokens(term, min_query_len=MIN_QUERY_LEN)
    if not tokens:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Search term must be at least {MIN_QUERY_LEN} characters",
        )

    matched = find_matching_items(db, tokens)
    if not matched:
        return []

    rows = (
        db.query(BinContent)
        .options(
            joinedload(BinContent.bin).joinedload(Bin.location),
            joinedload(BinContent.item),
        )
        .filter(BinContent.item_id.in_(matched.keys()))
        .all()
    )

    if location_id is not None:
        if location_id == "":
            rows = [r for r in rows if r.bin.location_id is None]
        else:
            rows = [r for r in rows if r.bin.location_id == location_id]

    rows.sort(
        key=lambda row: search_hit_sort_key(matched[row.item_id], row.bin_id)
    )

    return [
        ItemBinSearchHit(
            bin_id=row.bin_id,
            bin_name=row.bin.name,
            location_id=row.bin.location_id,
            location_name=row.bin.location.name if row.bin.location else None,
            item=row.item,
            quantity=row.quantity,
            is_coach=row.bin.is_coach,
        )
        for row in rows
    ]
