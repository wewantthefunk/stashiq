import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_auth_context
from app.database import get_db
from app.models import Action, Bin, InventoryLog, Item, Kit
from app.routers.bins import _bin_summary
from app.schemas import (
    BinSummary,
    CoachCreate,
    CoachIssue,
    CoachRemove,
    CoachReturn,
    TransferLine,
)
from app.stock import (
    checkin_action,
    checkout_action,
    coach_action,
    get_bin_or_404,
    guess_action_ids,
    move_stock,
)

router = APIRouter(prefix="/api/coaches", tags=["coaches"])


def _next_coach_id(db: Session) -> str:
    # Skip ids of removed coaches so their audit history stays separate.
    used = {r[0] for r in db.query(Bin.id).filter(Bin.id.like("COACH-%"))}
    used |= {
        r[0]
        for r in db.query(InventoryLog.bin_id)
        .filter(InventoryLog.bin_id.like("COACH-%"))
        .distinct()
    }
    numbers = [int(m[1]) for u in used if (m := re.fullmatch(r"COACH-(\d+)", u))]
    return f"COACH-{max(numbers, default=0) + 1}"


def _lines(db: Session, lines: list[TransferLine]) -> list[TransferLine]:
    ids = {line.item_id for line in lines}
    found = db.query(func.count(Item.id)).filter(Item.id.in_(ids)).scalar()
    if found != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    # Fixed order keeps concurrent transfers from deadlocking.
    return sorted(
        lines,
        key=lambda line: (str(line.item_id), getattr(line, "from_bin_id", None) or ""),
    )


def _note(base: str, extra: str | None) -> str:
    extra = (extra or "").strip()
    return f"{base} — {extra}" if extra else base


@router.post("", response_model=BinSummary, status_code=status.HTTP_201_CREATED)
def create_coach(
    body: CoachCreate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[AuthContext, Depends(get_auth_context)],
):
    duplicate = (
        db.query(Bin)
        .filter(Bin.is_coach.is_(True), func.lower(Bin.name) == body.name.lower())
        .first()
    )
    if duplicate:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"{duplicate.name} already exists"
        )
    row = Bin(
        id=_next_coach_id(db),
        name=body.name,
        location_notes=(body.notes or "").strip() or None,
        is_coach=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _bin_summary(row, is_empty=True)


@router.post("/{coach_id}/issue", status_code=status.HTTP_204_NO_CONTENT)
def issue_to_coach(
    coach_id: str,
    body: CoachIssue,
    db: Annotated[Session, Depends(get_db)],
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
):
    coach = get_bin_or_404(db, coach_id, coach=True)
    sources = {
        bin_id: get_bin_or_404(db, bin_id, coach=False)
        for bin_id in {line.from_bin_id for line in body.items if line.from_bin_id}
    }
    lines = _lines(db, body.items)
    notes = body.notes
    if body.kit_id:
        kit = db.get(Kit, body.kit_id)
        if kit is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Kit not found")
        notes = _note(kit.name, notes)
    coach_act = coach_action(db)
    out_act = checkout_action(db) if sources else None
    for line in lines:
        source = sources.get(line.from_bin_id)
        if source:
            move_stock(
                db,
                ctx,
                source,
                line.item_id,
                -line.quantity,
                out_act,
                _note(f"Issued to {coach.name}", notes),
            )
            note = f"Issued from {source.name} ({source.id})"
        else:
            note = "Previously issued (recorded without taking from storage)"
        move_stock(
            db, ctx, coach, line.item_id, line.quantity, coach_act, _note(note, notes)
        )
    db.commit()


@router.post("/{coach_id}/return", status_code=status.HTTP_204_NO_CONTENT)
def return_from_coach(
    coach_id: str,
    body: CoachReturn,
    db: Annotated[Session, Depends(get_db)],
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
):
    coach = get_bin_or_404(db, coach_id, coach=True)
    dest = get_bin_or_404(db, body.to_bin_id, coach=False)
    lines = _lines(db, body.items)
    coach_act = coach_action(db)
    in_act = checkin_action(db)
    for line in lines:
        move_stock(
            db,
            ctx,
            coach,
            line.item_id,
            -line.quantity,
            coach_act,
            _note(f"Returned to {dest.name} ({dest.id})", body.notes),
        )
        move_stock(
            db,
            ctx,
            dest,
            line.item_id,
            line.quantity,
            in_act,
            _note(f"Returned by {coach.name}", body.notes),
        )
    db.commit()


@router.post("/{coach_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_coach(
    coach_id: str,
    body: CoachRemove,
    db: Annotated[Session, Depends(get_db)],
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
):
    """Write off lost, damaged or mistakenly recorded gear."""
    coach = get_bin_or_404(db, coach_id, coach=True)
    action = db.get(Action, body.action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action not found")
    out_ids, in_ids = guess_action_ids(db)
    if action.id in out_ids + in_ids:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Use Return to check equipment back in"
        )
    for line in _lines(db, body.items):
        move_stock(
            db,
            ctx,
            coach,
            line.item_id,
            -line.quantity,
            action.id,
            _note(f"Removed: {action.name}", body.notes),
        )
    db.commit()
