from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_auth_context
from app.database import get_db
from app.models import Item, Kit, KitItem
from app.schemas import KitLineRead, KitRead, KitWrite

router = APIRouter(prefix="/api/kits", tags=["kits"])

DB = Annotated[Session, Depends(get_db)]
Ctx = Annotated[AuthContext, Depends(get_auth_context)]


def _read(kit: Kit) -> KitRead:
    lines = sorted(kit.lines, key=lambda line: line.item.name.lower())
    return KitRead(
        id=kit.id, name=kit.name, items=[KitLineRead.model_validate(l) for l in lines]
    )


def _get(db: Session, kit_id: UUID) -> Kit:
    kit = db.get(Kit, kit_id)
    if kit is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kit not found")
    return kit


def _save(db: Session, kit: Kit, body: KitWrite) -> KitRead:
    clash = db.query(Kit).filter(func.lower(Kit.name) == body.name.lower()).first()
    if clash is not None and clash.id != kit.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"A kit named {clash.name} already exists"
        )
    wanted = {line.item_id: line.quantity for line in body.items}
    if db.query(func.count(Item.id)).filter(Item.id.in_(wanted)).scalar() != len(
        wanted
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")

    kit.name = body.name
    for line in list(kit.lines):
        if line.item_id in wanted:
            line.quantity = wanted.pop(line.item_id)
        else:
            kit.lines.remove(line)
    kit.lines.extend(KitItem(item_id=i, quantity=q) for i, q in wanted.items())
    db.add(kit)
    db.commit()
    db.refresh(kit)
    return _read(kit)


@router.get("", response_model=list[KitRead])
def list_kits(db: DB, _: Ctx):
    return [_read(k) for k in db.query(Kit).order_by(func.lower(Kit.name)).all()]


@router.post("", response_model=KitRead, status_code=status.HTTP_201_CREATED)
def create_kit(body: KitWrite, db: DB, _: Ctx):
    return _save(db, Kit(), body)


@router.put("/{kit_id}", response_model=KitRead)
def update_kit(kit_id: UUID, body: KitWrite, db: DB, _: Ctx):
    return _save(db, _get(db, kit_id), body)


@router.delete("/{kit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kit(kit_id: UUID, db: DB, _: Ctx):
    db.delete(_get(db, kit_id))
    db.commit()
