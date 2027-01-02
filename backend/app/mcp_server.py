"""Read-only MCP (Model Context Protocol) endpoint for AI agents.

Exposes StashIQ inventory to agents such as the Equipment Manager without
giving them any way to change it:

* Only **viewer** API keys are accepted (admin/operator keys and login JWTs
  are refused), so a leaked connector credential can never adjust stock.
* Every tool below only runs SELECT queries; there is no write path.

Transport: MCP "Streamable HTTP" in stateless JSON mode. Clients POST
JSON-RPC messages to ``/mcp`` and get a JSON response back.

Authentication (either works):
* ``Authorization: Bearer stiq_...`` header on ``POST /mcp``; or
* the key in the URL, ``POST /mcp/k/stiq_...`` — for MCP clients that cannot
  send custom headers. Treat that URL like a password.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api_keys import API_KEY_PREFIX
from app.auth import VIEWER_ROLE, _load_api_key
from app.database import get_db
from app.item_search import find_matching_items, search_hit_sort_key, search_tokens
from app.log_views import inventory_log_row_to_view
from app.models import (
    Action,
    ApiKey,
    Bin,
    BinContent,
    InventoryLog,
    Item,
    Location,
    StockPolicy,
    User,
)
from app.stock import COACH_ACTION_ID, STATUSES, guess_action_ids, stock_levels

router = APIRouter(tags=["mcp"])

SERVER_NAME = "stashiq-readonly"
SERVER_VERSION = "1.1.0"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL_VERSION = SUPPORTED_PROTOCOL_VERSIONS[0]

MAX_HISTORY_ROWS = 2000

INSTRUCTIONS = (
    "Read-only access to StashIQ, the equipment inventory for Amazing Athletes / "
    "Little Medical School. Equipment is stored as items in bins; bins sit at "
    "locations. Every quantity change is logged in the history with an action "
    "(for example check-out, check-in, restock). Bins marked is_coach hold "
    "equipment issued to one coach; that equipment is not available stock. "
    "Use stock_status to find items that need reordering and list_coaches to "
    "see who has what. Nothing can be changed through this connector."
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class ToolInputError(ValueError):
    """Bad tool arguments; reported back to the model as a tool error."""


def _iso(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


def _parse_date(value: Any, field: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ToolInputError(f"{field} must be a date like 2026-12-01") from exc


def _parse_uuid(value: Any, field: str) -> UUID | None:
    if value in (None, ""):
        return None
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise ToolInputError(f"{field} must be an item id from list_items") from exc


def _int_arg(args: dict, field: str, default: int, lo: int, hi: int) -> int:
    raw = args.get(field, default)
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ToolInputError(f"{field} must be a whole number") from exc
    return max(lo, min(hi, value))


def _str_list(args: dict, field: str) -> list[str]:
    raw = args.get(field) or []
    if isinstance(raw, str):
        raw = [raw]
    return [str(v).strip() for v in raw if str(v).strip()]


def _location_dict(loc: Location | None) -> dict | None:
    if loc is None:
        return None
    return {"id": loc.id, "name": loc.name, "address": loc.address}


def _item_dict(item: Item) -> dict:
    return {
        "id": str(item.id),
        "name": item.name,
        "category": item.category,
        "sku": item.sku,
    }


# ---------------------------------------------------------------------------
# Tools (all read-only)
# ---------------------------------------------------------------------------


def tool_list_locations(db: Session, args: dict) -> dict:
    rows = db.query(Location).order_by(Location.id).all()
    bin_counts = dict(
        db.query(Bin.location_id, func.count(Bin.id))
        .filter(Bin.is_coach.is_(False))
        .group_by(Bin.location_id)
        .all()
    )
    return {
        "locations": [
            {**_location_dict(loc), "bin_count": bin_counts.get(loc.id, 0)}
            for loc in rows
        ],
        "bins_without_location": bin_counts.get(None, 0),
        "coach_bins": db.query(func.count(Bin.id))
        .filter(Bin.is_coach.is_(True))
        .scalar(),
    }


def tool_list_bins(db: Session, args: dict) -> dict:
    location_id = args.get("location_id")
    include_contents = bool(args.get("include_contents", True))

    q = db.query(Bin).options(
        joinedload(Bin.location),
        joinedload(Bin.contents).joinedload(BinContent.item),
    )
    if location_id is not None:
        if location_id == "":
            q = q.filter(Bin.location_id.is_(None))
        else:
            q = q.filter(Bin.location_id == location_id)
    bin_type = args.get("bin_type") or "all"
    if bin_type not in ("all", "storage", "coach"):
        raise ToolInputError("bin_type must be all, storage or coach")
    if bin_type != "all":
        q = q.filter(Bin.is_coach.is_(bin_type == "coach"))
    bins = q.order_by(Bin.id).all()

    out = []
    for b in bins:
        stocked = [c for c in b.contents if c.quantity > 0]
        entry: dict[str, Any] = {
            "id": b.id,
            "name": b.name,
            "is_coach": bool(b.is_coach),
            "location": _location_dict(b.location),
            "location_notes": b.location_notes,
            "updated_at": _iso(b.updated_at),
            "distinct_items": len(stocked),
            "total_units": sum(c.quantity for c in stocked),
        }
        if include_contents:
            entry["contents"] = [
                {**_item_dict(c.item), "quantity": c.quantity}
                for c in sorted(
                    stocked, key=lambda c: (-c.quantity, c.item.name.casefold())
                )
            ]
        out.append(entry)
    return {"bins": out, "count": len(out)}


def tool_get_bin(db: Session, args: dict) -> dict:
    bin_id = str(args.get("bin_id") or "").strip()
    if not bin_id:
        raise ToolInputError("bin_id is required")
    b = (
        db.query(Bin)
        .options(
            joinedload(Bin.location),
            joinedload(Bin.contents).joinedload(BinContent.item),
        )
        .filter(Bin.id == bin_id)
        .first()
    )
    if b is None:
        raise ToolInputError(f"No bin with id {bin_id!r}")
    return {
        "id": b.id,
        "name": b.name,
        "is_coach": bool(b.is_coach),
        "location": _location_dict(b.location),
        "location_notes": b.location_notes,
        "updated_at": _iso(b.updated_at),
        "contents": [
            {
                **_item_dict(c.item),
                "quantity": c.quantity,
                "updated_at": _iso(c.updated_at),
            }
            for c in sorted(
                b.contents, key=lambda c: (-c.quantity, c.item.name.casefold())
            )
        ],
    }


def tool_list_items(db: Session, args: dict) -> dict:
    category = (args.get("category") or "").strip()
    q = db.query(Item)
    if category:
        q = q.filter(func.lower(Item.category) == category.lower())
    items = q.order_by(Item.name).all()
    policies = {p.item_id: p for p in db.query(StockPolicy).all()}
    return {
        "items": [
            {
                **_item_dict(i),
                "min_quantity": (
                    policies[i.id].min_quantity if i.id in policies else None
                ),
                "target_quantity": (
                    policies[i.id].target_quantity if i.id in policies else None
                ),
            }
            for i in items
        ],
        "count": len(items),
    }


def tool_search_items(db: Session, args: dict) -> dict:
    term = str(args.get("query") or "").strip()
    tokens = search_tokens(term, min_query_len=2)
    if not tokens:
        raise ToolInputError("query must be at least 2 characters")
    matched = find_matching_items(db, tokens)
    if not matched:
        return {"results": [], "count": 0}

    rows = (
        db.query(BinContent)
        .options(
            joinedload(BinContent.bin).joinedload(Bin.location),
            joinedload(BinContent.item),
        )
        .filter(BinContent.item_id.in_(matched.keys()))
        .all()
    )
    location_id = args.get("location_id")
    if location_id:
        rows = [r for r in rows if r.bin.location_id == location_id]
    rows.sort(key=lambda r: search_hit_sort_key(matched[r.item_id], r.bin_id))
    return {
        "results": [
            {
                **_item_dict(r.item),
                "match": matched[r.item_id],
                "quantity": r.quantity,
                "bin_id": r.bin_id,
                "bin_name": r.bin.name,
                "is_coach": bool(r.bin.is_coach),
                "location": _location_dict(r.bin.location),
            }
            for r in rows
        ],
        "count": len(rows),
    }


def tool_inventory_totals(db: Session, args: dict) -> dict:
    category = (args.get("category") or "").strip().lower()
    location_id = args.get("location_id")
    include_zero = bool(args.get("include_zero", False))

    rows = (
        db.query(BinContent)
        .options(
            joinedload(BinContent.bin).joinedload(Bin.location),
            joinedload(BinContent.item),
        )
        .all()
    )
    per_item: dict[UUID, dict] = {}
    with_coaches: dict[UUID, int] = defaultdict(int)
    for r in rows:
        if location_id and r.bin.location_id != location_id:
            continue
        if category and (r.item.category or "").lower() != category:
            continue
        e = per_item.setdefault(
            r.item_id,
            {
                **_item_dict(r.item),
                "total_quantity": 0,
                "by_location": defaultdict(int),
                "bins": [],
            },
        )
        if r.bin.is_coach:
            with_coaches[r.item_id] += r.quantity
            continue
        e["total_quantity"] += r.quantity
        if r.quantity > 0:
            loc_name = r.bin.location.name if r.bin.location else "(no location)"
            e["by_location"][loc_name] += r.quantity
            e["bins"].append(
                {"bin_id": r.bin_id, "bin_name": r.bin.name, "quantity": r.quantity}
            )

    if include_zero:
        items_q = db.query(Item)
        for item in items_q.all():
            if category and (item.category or "").lower() != category:
                continue
            per_item.setdefault(
                item.id,
                {
                    **_item_dict(item),
                    "total_quantity": 0,
                    "by_location": {},
                    "bins": [],
                },
            )

    totals = []
    for item_id, e in per_item.items():
        e["with_coaches_quantity"] = with_coaches.get(item_id, 0)
        if (
            not include_zero
            and e["total_quantity"] <= 0
            and e["with_coaches_quantity"] <= 0
        ):
            continue
        e["by_location"] = dict(e["by_location"])
        totals.append(e)
    totals.sort(key=lambda e: (e["category"] or "", e["name"].lower()))
    return {"items": totals, "count": len(totals)}


def tool_list_actions(db: Session, args: dict) -> dict:
    return {
        "actions": [
            {"id": a.id, "name": a.name}
            for a in db.query(Action).order_by(Action.id).all()
        ]
    }


def _history_query(db: Session):
    return (
        db.query(
            InventoryLog, User.username, ApiKey.label, Item.name, Bin.name, Action.name
        )
        .outerjoin(User, InventoryLog.user_id == User.id)
        .outerjoin(ApiKey, InventoryLog.api_key_id == ApiKey.id)
        .join(Item, InventoryLog.item_id == Item.id)
        .outerjoin(Bin, InventoryLog.bin_id == Bin.id)
        .outerjoin(Action, InventoryLog.action_id == Action.id)
    )


def _apply_date_range(q, from_date: date | None, to_date: date | None):
    if from_date and to_date and from_date > to_date:
        raise ToolInputError("from_date must be on or before to_date")
    if from_date:
        q = q.filter(InventoryLog.timestamp >= datetime.combine(from_date, time.min))
    if to_date:
        q = q.filter(
            InventoryLog.timestamp
            < datetime.combine(to_date, time.min) + timedelta(days=1)
        )
    return q


def tool_inventory_history(db: Session, args: dict) -> dict:
    q = _history_query(db)
    item_id = _parse_uuid(args.get("item_id"), "item_id")
    if item_id:
        q = q.filter(InventoryLog.item_id == item_id)
    if args.get("bin_id"):
        q = q.filter(InventoryLog.bin_id == str(args["bin_id"]))
    action_ids = _str_list(args, "action_ids")
    if action_ids:
        q = q.filter(InventoryLog.action_id.in_(action_ids))
    q = _apply_date_range(
        q,
        _parse_date(args.get("from_date"), "from_date"),
        _parse_date(args.get("to_date"), "to_date"),
    )
    limit = _int_arg(args, "limit", 200, 1, MAX_HISTORY_ROWS)
    rows = q.order_by(InventoryLog.timestamp.desc()).limit(limit + 1).all()
    truncated = len(rows) > limit
    rows = rows[:limit]

    entries = []
    for log, username, key_label, item_name, bin_name, action_name in rows:
        view = inventory_log_row_to_view(
            log, username, key_label, item_name, bin_name, action_name
        )
        entries.append(
            {
                "timestamp": _iso(view.timestamp),
                "item_id": str(view.item_id),
                "item_name": view.item_name,
                "bin_id": view.bin_id,
                "bin_name": view.bin_name,
                "action_id": view.action_id,
                "action_name": view.action_name,
                "change_amount": view.change_amount,
                "previous_quantity": view.previous_quantity,
                "new_quantity": view.new_quantity,
                "by": view.username,
                "notes": view.notes,
            }
        )
    return {"entries": entries, "count": len(entries), "truncated": truncated}


def tool_outstanding_checkouts(db: Session, args: dict) -> dict:
    """Check-outs not yet matched by check-ins, per item across all bins.

    Equipment does not have to come back to the bin it left from, so
    check-outs and check-ins are compared per item, not per bin.
    """
    checkout_ids = _str_list(args, "checkout_action_ids")
    checkin_ids = _str_list(args, "checkin_action_ids")
    guessed = False
    if not checkout_ids:
        guess_out, guess_in = guess_action_ids(db)
        checkout_ids = guess_out
        checkin_ids = checkin_ids or guess_in
        guessed = True
    if not checkout_ids:
        return {
            "outstanding": [],
            "note": (
                "No check-out action found. Call list_actions and pass "
                "checkout_action_ids (and checkin_action_ids)."
            ),
        }

    since = _parse_date(args.get("since"), "since") or (
        date.today() - timedelta(days=90)
    )
    q = (
        db.query(
            InventoryLog.item_id,
            InventoryLog.bin_id,
            InventoryLog.action_id,
            func.sum(InventoryLog.change_amount),
            func.max(InventoryLog.timestamp),
        )
        .filter(InventoryLog.action_id.in_(checkout_ids + checkin_ids))
        # Only the storage side of coach transfers counts.
        .filter(InventoryLog.action_id != COACH_ACTION_ID)
        .filter(
            InventoryLog.bin_id.notin_(db.query(Bin.id).filter(Bin.is_coach.is_(True)))
        )
        .filter(InventoryLog.timestamp >= datetime.combine(since, time.min))
        .group_by(InventoryLog.item_id, InventoryLog.bin_id, InventoryLog.action_id)
    )
    agg: dict[UUID, dict] = {}
    for item_id, bin_id, action_id, total, last_ts in q.all():
        e = agg.setdefault(
            item_id,
            {
                "out": 0,
                "in": 0,
                "last_checkout": None,
                "out_bins": defaultdict(int),
                "in_bins": defaultdict(int),
            },
        )
        amount = abs(int(total or 0))
        if action_id in checkout_ids:
            e["out"] += amount
            e["out_bins"][bin_id] += amount
            if last_ts and (e["last_checkout"] is None or last_ts > e["last_checkout"]):
                e["last_checkout"] = last_ts
        else:
            e["in"] += amount
            e["in_bins"][bin_id] += amount

    items = (
        {i.id: i for i in db.query(Item).filter(Item.id.in_(agg.keys())).all()}
        if agg
        else {}
    )
    bin_ids = {b for e in agg.values() for b in (*e["out_bins"], *e["in_bins"])}
    bins = (
        {b.id: b for b in db.query(Bin).filter(Bin.id.in_(bin_ids)).all()}
        if bin_ids
        else {}
    )

    def _bins(counts: dict[str, int]) -> list[dict]:
        return [
            {
                "bin_id": bid,
                "bin_name": bins[bid].name if bid in bins else f"{bid} (removed)",
                "quantity": qty,
            }
            for bid, qty in sorted(counts.items())
        ]

    outstanding = []
    for item_id, e in agg.items():
        net = e["out"] - e["in"]
        if net <= 0:
            continue
        item = items.get(item_id)
        outstanding.append(
            {
                "item_id": str(item_id),
                "item_name": item.name if item else str(item_id),
                "category": item.category if item else None,
                "checked_out": e["out"],
                "checked_in": e["in"],
                "still_out": net,
                "last_checkout": _iso(e["last_checkout"]),
                "checked_out_from": _bins(e["out_bins"]),
                "returned_to": _bins(e["in_bins"]),
            }
        )
    outstanding.sort(key=lambda r: r["last_checkout"] or "")
    return {
        "since": since.isoformat(),
        "checkout_action_ids": checkout_ids,
        "checkin_action_ids": checkin_ids,
        "action_ids_were_guessed": guessed,
        "outstanding": outstanding,
        "count": len(outstanding),
        "note": (
            "Check-outs and check-ins are compared per item across all bins "
            "(gear may be returned to any bin) since the 'since' date; items "
            "checked out before that date are not counted."
        ),
    }


def tool_stock_status(db: Session, args: dict) -> dict:
    category = (args.get("category") or "").strip().lower()
    wanted = args.get("status") or None
    if wanted and wanted not in STATUSES:
        raise ToolInputError(f"status must be one of {', '.join(STATUSES)}")
    needs_only = bool(args.get("needs_order_only", False))

    levels = [
        lv
        for lv in stock_levels(db)
        if not category or (lv["item"].category or "").lower() == category
    ]
    monitored = [lv for lv in levels if lv["status"]]
    monitored.sort(
        key=lambda lv: (STATUSES.index(lv["status"]), lv["item"].name.lower())
    )
    counts = {s: sum(1 for lv in monitored if lv["status"] == s) for s in STATUSES}

    out = []
    for lv in monitored:
        if wanted and lv["status"] != wanted:
            continue
        if needs_only and not lv["needs_order"]:
            continue
        order = lv["order"]
        out.append(
            {
                **_item_dict(lv["item"]),
                "status": lv["status"],
                "needs_order": lv["needs_order"],
                "available_quantity": lv["available"],
                "min_quantity": lv["min_quantity"],
                "target_quantity": lv["target_quantity"],
                "suggested_order_quantity": lv["suggested_order_quantity"],
                "on_order": (
                    {**order, "ordered_at": _iso(order["ordered_at"])}
                    if order
                    else None
                ),
                "with_coaches_quantity": lv["with_coaches"],
                "bins": lv["bins"],
            }
        )
    return {
        "items": out,
        "count": len(out),
        "counts_by_status": counts,
        "unmonitored_items": len(levels) - len(monitored),
        "note": (
            "available_quantity sums storage bins only; equipment in coach bins is "
            "excluded. 'out' means none available, 'low' means at or below "
            "min_quantity. Items with an open order are 'on_order' and do not need "
            "ordering. suggested_order_quantity refills to target_quantity and is "
            "null when no target is set. Items without a minimum are not listed."
        ),
    }


def tool_list_coaches(db: Session, args: dict) -> dict:
    name = (args.get("name") or "").strip().lower()
    rows = (
        db.query(Bin)
        .options(joinedload(Bin.contents).joinedload(BinContent.item))
        .filter(Bin.is_coach.is_(True))
        .all()
    )
    out = []
    for b in sorted(rows, key=lambda b: b.name.lower()):
        if name and name not in b.name.lower():
            continue
        held = sorted(
            (c for c in b.contents if c.quantity > 0),
            key=lambda c: (-c.quantity, c.item.name.casefold()),
        )
        out.append(
            {
                "bin_id": b.id,
                "name": b.name,
                "notes": b.location_notes,
                "updated_at": _iso(b.updated_at),
                "total_units": sum(c.quantity for c in held),
                "equipment": [
                    {**_item_dict(c.item), "quantity": c.quantity} for c in held
                ],
            }
        )
    return {"coaches": out, "count": len(out)}


_DATE = {"type": "string", "description": "Date as YYYY-MM-DD"}

TOOLS: dict[str, dict[str, Any]] = {
    "list_locations": {
        "fn": tool_list_locations,
        "description": "List storage locations (e.g. van, storage unit, school) with how many bins each has.",
        "schema": {"type": "object", "properties": {}},
    },
    "list_bins": {
        "fn": tool_list_bins,
        "description": "List bins with their location and current contents (items and quantities). Optionally filter to one location or to storage/coach bins. is_coach marks equipment issued to a coach.",
        "schema": {
            "type": "object",
            "properties": {
                "location_id": {
                    "type": "string",
                    "description": "Only bins at this location id; empty string for bins with no location.",
                },
                "bin_type": {
                    "type": "string",
                    "enum": ["all", "storage", "coach"],
                    "description": "Storage bins, coach bins, or all (default all).",
                },
                "include_contents": {
                    "type": "boolean",
                    "description": "Include each bin's items (default true).",
                },
            },
        },
    },
    "get_bin": {
        "fn": tool_get_bin,
        "description": "Get one bin's details and full contents, including items at zero.",
        "schema": {
            "type": "object",
            "properties": {"bin_id": {"type": "string"}},
            "required": ["bin_id"],
        },
    },
    "list_items": {
        "fn": tool_list_items,
        "description": "List the equipment catalog (every item type, with category and SKU), optionally for one category.",
        "schema": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
        },
    },
    "search_items": {
        "fn": tool_search_items,
        "description": "Typo-tolerant search for equipment by name, category or SKU; returns which bins hold it and how many.",
        "schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "location_id": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    "inventory_totals": {
        "fn": tool_inventory_totals,
        "description": "Total available quantity of each item across storage bins, with a breakdown by location and bin. Equipment issued to coaches is excluded from total_quantity and reported as with_coaches_quantity. Use this to compare against equipment requirements.",
        "schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "location_id": {"type": "string"},
                "include_zero": {
                    "type": "boolean",
                    "description": "Also list catalog items with no stock (default false).",
                },
            },
        },
    },
    "list_actions": {
        "fn": tool_list_actions,
        "description": "List the action types used in the history (e.g. CHECKOUT, CHECKIN, RESTOCK, DAMAGED).",
        "schema": {"type": "object", "properties": {}},
    },
    "inventory_history": {
        "fn": tool_inventory_history,
        "description": "History of quantity changes (additions, removals, check-outs, check-ins), newest first. Filter by item, bin, action and date range.",
        "schema": {
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "bin_id": {"type": "string"},
                "action_ids": {"type": "array", "items": {"type": "string"}},
                "from_date": _DATE,
                "to_date": _DATE,
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_HISTORY_ROWS,
                    "description": "Max entries (default 200).",
                },
            },
        },
    },
    "outstanding_checkouts": {
        "fn": tool_outstanding_checkouts,
        "description": "Equipment checked out and not yet checked back in, per item across all bins (gear may be returned to any bin), since a date (default 90 days ago). Action ids are guessed from names unless given.",
        "schema": {
            "type": "object",
            "properties": {
                "since": _DATE,
                "checkout_action_ids": {"type": "array", "items": {"type": "string"}},
                "checkin_action_ids": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    "stock_status": {
        "fn": tool_stock_status,
        "description": "Compare available stock with each item's minimum. Shows which items need reordering (needs_order), how many to order, and which are already on order. Use this to create reorder action items.",
        "schema": {
            "type": "object",
            "properties": {
                "needs_order_only": {
                    "type": "boolean",
                    "description": "Only items that are out or low and not already on order (default false).",
                },
                "status": {"type": "string", "enum": list(STATUSES)},
                "category": {"type": "string"},
            },
        },
    },
    "list_coaches": {
        "fn": tool_list_coaches,
        "description": "List coaches and the equipment currently issued to each. Use inventory_history with a coach's bin_id for issue and return dates.",
        "schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Filter by part of the coach's name.",
                },
            },
        },
    },
}


def _tool_listing() -> list[dict]:
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["schema"],
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        }
        for name, spec in TOOLS.items()
    ]


# ---------------------------------------------------------------------------
# JSON-RPC handling
# ---------------------------------------------------------------------------


def _rpc_result(msg_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _rpc_error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _call_tool(db: Session, params: dict) -> dict:
    name = params.get("name")
    args = params.get("arguments") or {}
    spec = TOOLS.get(name)
    if spec is None:
        raise KeyError(name)
    if not isinstance(args, dict):
        args = {}
    try:
        data = spec["fn"](db, args)
    except ToolInputError as exc:
        return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    finally:
        # Belt and braces: never leave anything pending on this session.
        db.rollback()
    return {
        "content": [{"type": "text", "text": json.dumps(data, default=_iso)}],
        "structuredContent": data,
        "isError": False,
    }


def _handle_message(db: Session, msg: Any) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _rpc_error(None, -32600, "Invalid Request")
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if "method" not in msg:
        return None  # a response from the client; nothing to do
    if msg_id is None:
        return None  # notification (e.g. notifications/initialized)

    if method == "initialize":
        requested = params.get("protocolVersion")
        version = (
            requested
            if requested in SUPPORTED_PROTOCOL_VERSIONS
            else LATEST_PROTOCOL_VERSION
        )
        return _rpc_result(
            msg_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            },
        )
    if method == "ping":
        return _rpc_result(msg_id, {})
    if method == "tools/list":
        return _rpc_result(msg_id, {"tools": _tool_listing()})
    if method == "tools/call":
        try:
            return _rpc_result(msg_id, _call_tool(db, params))
        except KeyError:
            return _rpc_error(msg_id, -32602, f"Unknown tool: {params.get('name')}")
    if method in ("resources/list", "prompts/list"):
        key = method.split("/")[0]
        return _rpc_result(msg_id, {key: []})
    return _rpc_error(msg_id, -32601, f"Method not found: {method}")


def _unauthorized(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content=_rpc_error(None, -32001, detail),
        headers={"WWW-Authenticate": 'Bearer realm="stashiq-mcp"'},
    )


def _authenticate(db: Session, token: str | None) -> ApiKey | JSONResponse:
    if not token or not token.startswith(API_KEY_PREFIX):
        return _unauthorized("A StashIQ viewer API key (stiq_...) is required")
    key = _load_api_key(token, db)
    if key is None:
        return _unauthorized("API key not recognised or revoked")
    if key.role != VIEWER_ROLE:
        return JSONResponse(
            status_code=403,
            content=_rpc_error(
                None,
                -32001,
                "The MCP connector only accepts read-only viewer keys. "
                "Create one under Admin > API keys with role Viewer.",
            ),
        )
    return key


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


async def _serve(request: Request, db: Session, token: str | None) -> Response:
    auth = _authenticate(db, token)
    if isinstance(auth, JSONResponse):
        return auth

    try:
        payload = json.loads(await request.body() or b"null")
    except json.JSONDecodeError:
        return JSONResponse(
            status_code=400, content=_rpc_error(None, -32700, "Parse error")
        )

    if isinstance(payload, list):
        replies = [
            r for r in (_handle_message(db, m) for m in payload) if r is not None
        ]
        return JSONResponse(replies) if replies else Response(status_code=202)

    reply = _handle_message(db, payload)
    if reply is None:
        return Response(status_code=202)
    headers = {}
    if isinstance(payload, dict) and payload.get("method") == "initialize":
        headers["MCP-Protocol-Version"] = reply.get("result", {}).get(
            "protocolVersion", LATEST_PROTOCOL_VERSION
        )
    return JSONResponse(reply, headers=headers)


@router.post("/mcp")
async def mcp_endpoint(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _serve(request, db, _bearer(request))


@router.post("/mcp/k/{api_key}")
async def mcp_endpoint_key_in_path(
    api_key: str, request: Request, db: Session = Depends(get_db)
) -> Response:
    return await _serve(request, db, _bearer(request) or api_key)


def _no_stream() -> Response:
    # Stateless server: no server-initiated SSE stream and no sessions to end.
    return Response(status_code=405, headers={"Allow": "POST"})


@router.get("/mcp")
@router.delete("/mcp")
def mcp_no_stream() -> Response:
    return _no_stream()


@router.get("/mcp/k/{api_key}")
@router.delete("/mcp/k/{api_key}")
def mcp_no_stream_key(api_key: str) -> Response:
    return _no_stream()
