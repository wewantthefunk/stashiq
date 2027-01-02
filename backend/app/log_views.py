from app.models import Action, Bin, InventoryLog, Item, User
from app.schemas import InventoryLogView


def inventory_log_row_to_view(
    log: InventoryLog,
    username: str | None,
    api_key_label: str | None,
    item_name: str,
    bin_name: str | None,
    action_name: str | None,
) -> InventoryLogView:
    if username:
        actor = username
    elif api_key_label:
        actor = f"API key · {api_key_label}"
    else:
        actor = "unknown"

    return InventoryLogView(
        id=log.id,
        bin_id=log.bin_id,
        bin_name=bin_name or f"{log.bin_id} (removed)",
        action_id=log.action_id,
        action_name=(
            action_name
            if action_name
            else (f"{log.action_id} (removed)" if log.action_id else None)
        ),
        item_id=log.item_id,
        item_name=item_name,
        user_id=log.user_id,
        api_key_id=log.api_key_id,
        username=actor,
        change_amount=log.change_amount,
        previous_quantity=log.previous_quantity,
        new_quantity=log.new_quantity,
        notes=log.notes,
        timestamp=log.timestamp,
    )


def query_log_rows(db, *, bin_id=None, user_id=None, limit=100):
    from app.models import ApiKey

    q = (
        db.query(
            InventoryLog,
            User.username,
            ApiKey.label,
            Item.name,
            Bin.name,
            Action.name,
        )
        .outerjoin(User, InventoryLog.user_id == User.id)
        .outerjoin(ApiKey, InventoryLog.api_key_id == ApiKey.id)
        .join(Item, InventoryLog.item_id == Item.id)
        .outerjoin(Bin, InventoryLog.bin_id == Bin.id)
        .outerjoin(Action, InventoryLog.action_id == Action.id)
        .order_by(InventoryLog.timestamp.desc())
    )
    if bin_id:
        q = q.filter(InventoryLog.bin_id == bin_id)
    if user_id:
        q = q.filter(InventoryLog.user_id == user_id)
    return q.limit(limit).all()
