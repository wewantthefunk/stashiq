from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_auth_context
from app.database import get_db
from app.models import Action, Item, StockPolicy
from app.schemas import ItemRead, StockOrderCreate, StockOrderReceive, StockThresholds
from app.stock import clear_order, get_bin_or_404, move_stock, stock_levels

router = APIRouter(prefix="/api/stock", tags=["stock"])

DB = Annotated[Session, Depends(get_db)]
Ctx = Annotated[AuthContext, Depends(get_auth_context)]


def _encode(level: dict) -> dict:
    return jsonable_encoder({**level, "item": ItemRead.model_validate(level["item"])})


def _one(db: Session, item_id: UUID) -> dict:
    return _encode(stock_levels(db, item_id)[0])


def _locked_policy(db: Session, item_id: UUID) -> StockPolicy | None:
    if db.get(Item, item_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return db.get(StockPolicy, item_id, with_for_update=True, populate_existing=True)


def _require_policy(db: Session, item_id: UUID) -> StockPolicy:
    policy = _locked_policy(db, item_id)
    if policy is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Set a minimum for this item first"
        )
    return policy


def _require_order(db: Session, item_id: UUID) -> StockPolicy:
    policy = _require_policy(db, item_id)
    if policy.on_order_quantity <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "This item has no open order")
    return policy


@router.get("")
def list_stock(db: DB, _: Ctx):
    return [_encode(level) for level in stock_levels(db)]


@router.put("/{item_id}/thresholds")
def set_thresholds(item_id: UUID, body: StockThresholds, db: DB, _: Ctx):
    if body.target_quantity is not None and body.target_quantity <= body.min_quantity:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Restock target must be higher than the minimum",
        )
    policy = _locked_policy(db, item_id)
    if policy is None:
        policy = StockPolicy(item_id=item_id, on_order_quantity=0)
        db.add(policy)
    policy.min_quantity = body.min_quantity
    policy.target_quantity = body.target_quantity
    db.commit()
    return _one(db, item_id)


@router.delete("/{item_id}/thresholds")
def remove_thresholds(item_id: UUID, db: DB, _: Ctx):
    policy = _require_policy(db, item_id)
    if policy.on_order_quantity > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Receive or cancel the open order first"
        )
    db.delete(policy)
    db.commit()
    return _one(db, item_id)


@router.post("/{item_id}/order")
def place_order(item_id: UUID, body: StockOrderCreate, db: DB, ctx: Ctx):
    policy = _require_policy(db, item_id)
    if policy.on_order_quantity > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{policy.ordered_by} already ordered {policy.on_order_quantity}",
        )
    policy.on_order_quantity = body.quantity
    policy.ordered_at = datetime.utcnow()
    policy.ordered_by = ctx.actor_name
    policy.order_note = (body.note or "").strip() or None
    db.commit()
    return _one(db, item_id)


@router.delete("/{item_id}/order")
def cancel_order(item_id: UUID, db: DB, _: Ctx):
    clear_order(_require_order(db, item_id))
    db.commit()
    return _one(db, item_id)


@router.post("/{item_id}/order/receive")
def receive_order(item_id: UUID, body: StockOrderReceive, db: DB, ctx: Ctx):
    policy = _require_order(db, item_id)
    dest = get_bin_or_404(db, body.bin_id, coach=False)
    if db.get(Action, body.action_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action not found")
    note = "Order received" + (f" — {policy.order_note}" if policy.order_note else "")
    move_stock(db, ctx, dest, item_id, body.quantity, body.action_id, note)
    remaining = policy.on_order_quantity - body.quantity
    if body.close_order or remaining <= 0:
        clear_order(policy)
    else:
        policy.on_order_quantity = remaining
    db.commit()
    return _one(db, item_id)
