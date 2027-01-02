"""Shared inventory movement and stock-level logic."""

from collections import defaultdict
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.auth import AuthContext
from app.models import Action, Bin, BinContent, InventoryLog, Item, StockPolicy

# Coach-side log entries use their own action so that check-out/check-in
# totals only ever see the storage side of a transfer.
COACH_ACTION_ID = "COACH_GEAR"
COACH_ACTION_NAME = "Coach equipment"

STATUSES = ("out", "low", "on_order", "stocked")


def guess_action_ids(db: Session) -> tuple[list[str], list[str]]:
    out_ids, in_ids = [], []
    for a in db.query(Action).order_by(Action.id).all():
        if a.id == COACH_ACTION_ID:
            continue
        text = (
            f"{a.id} {a.name}".lower()
            .replace("-", "")
            .replace("_", "")
            .replace(" ", "")
        )
        if "checkout" in text or "checkedout" in text:
            out_ids.append(a.id)
        elif "checkin" in text or "checkedin" in text or "return" in text:
            in_ids.append(a.id)
    return out_ids, in_ids


def _ensure_action(db: Session, action_id: str, name: str) -> str:
    if db.get(Action, action_id) is None:
        db.add(Action(id=action_id, name=name))
        db.flush()
    return action_id


def checkout_action(db: Session) -> str:
    ids, _ = guess_action_ids(db)
    if "CHECKOUT" in ids:
        return "CHECKOUT"
    return ids[0] if ids else _ensure_action(db, "CHECKOUT", "Checkout equipment")


def checkin_action(db: Session) -> str:
    _, ids = guess_action_ids(db)
    if "CHECKIN" in ids:
        return "CHECKIN"
    return ids[0] if ids else _ensure_action(db, "CHECKIN", "Checkin equipment")


def coach_action(db: Session) -> str:
    return _ensure_action(db, COACH_ACTION_ID, COACH_ACTION_NAME)


def get_bin_or_404(db: Session, bin_id: str, *, coach: bool) -> Bin:
    row = db.get(Bin, bin_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bin not found")
    if bool(row.is_coach) != coach:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{row.name} is not a {'coach' if coach else 'storage'} bin",
        )
    return row


def move_stock(
    db: Session,
    ctx: AuthContext,
    bin_row: Bin,
    item_id: UUID,
    change: int,
    action_id: str,
    notes: str | None,
) -> None:
    """Change one bin's quantity and log it. The caller commits."""
    content = (
        db.query(BinContent)
        .filter(BinContent.bin_id == bin_row.id, BinContent.item_id == item_id)
        .with_for_update()
        .first()
    )
    previous = content.quantity if content else 0
    new_qty = previous + change
    if new_qty < 0:
        item = db.get(Item, item_id)
        db.rollback()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Only {previous} × {item.name if item else 'item'} in {bin_row.name}",
        )
    now = datetime.utcnow()
    if content is None:
        db.add(BinContent(bin_id=bin_row.id, item_id=item_id, quantity=new_qty))
    else:
        content.quantity = new_qty
        content.updated_at = now
    db.add(
        InventoryLog(
            bin_id=bin_row.id,
            action_id=action_id,
            item_id=item_id,
            user_id=ctx.user.id if ctx.user else None,
            api_key_id=ctx.api_key.id if ctx.api_key else None,
            change_amount=change,
            previous_quantity=previous,
            new_quantity=new_qty,
            notes=notes[:512] if notes else None,
            timestamp=now,
        )
    )
    bin_row.updated_at = now
    # The session doesn't autoflush; later lines must see this change.
    db.flush()


def clear_order(policy: StockPolicy) -> None:
    policy.on_order_quantity = 0
    policy.ordered_at = None
    policy.ordered_by = None
    policy.order_note = None


def stock_status(available: int, policy: StockPolicy | None) -> str | None:
    if policy is None:
        return None
    if policy.on_order_quantity > 0:
        return "on_order"
    if available <= 0:
        return "out"
    if available <= policy.min_quantity:
        return "low"
    return "stocked"


def stock_levels(db: Session, item_id: UUID | None = None) -> list[dict]:
    """Availability per catalog item. Coach bins never count as available."""
    items_q = db.query(Item).order_by(Item.name)
    contents_q = (
        db.query(BinContent)
        .options(joinedload(BinContent.bin))
        .filter(BinContent.quantity > 0)
        .order_by(BinContent.bin_id)
    )
    if item_id is not None:
        items_q = items_q.filter(Item.id == item_id)
        contents_q = contents_q.filter(BinContent.item_id == item_id)

    storage: dict[UUID, list[dict]] = defaultdict(list)
    coaches: dict[UUID, list[dict]] = defaultdict(list)
    for c in contents_q.all():
        bucket = coaches if c.bin.is_coach else storage
        bucket[c.item_id].append(
            {"bin_id": c.bin_id, "bin_name": c.bin.name, "quantity": c.quantity}
        )
    policies = {p.item_id: p for p in db.query(StockPolicy).all()}

    levels = []
    for item in items_q.all():
        available = sum(h["quantity"] for h in storage[item.id])
        policy = policies.get(item.id)
        state = stock_status(available, policy)
        needs_order = state in ("out", "low")
        target = policy.target_quantity if policy else None
        levels.append(
            {
                "item": item,
                "available": available,
                "with_coaches": sum(h["quantity"] for h in coaches[item.id]),
                "bins": storage[item.id],
                "coaches": coaches[item.id],
                "min_quantity": policy.min_quantity if policy else None,
                "target_quantity": target,
                "status": state,
                "needs_order": needs_order,
                "suggested_order_quantity": (
                    target - available if needs_order and target else None
                ),
                "order": (
                    {
                        "quantity": policy.on_order_quantity,
                        "ordered_at": policy.ordered_at,
                        "ordered_by": policy.ordered_by,
                        "note": policy.order_note,
                    }
                    if policy and policy.on_order_quantity > 0
                    else None
                ),
            }
        )
    return levels
