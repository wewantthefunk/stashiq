"""Viewer API keys are strictly read-only across the whole API."""

import pytest

from app.main import app
from app.models import BinContent, InventoryLog

READ_ONLY = {"GET", "HEAD", "OPTIONS"}


def _make_key(client, admin_headers, role="viewer", label="Equipment Manager"):
    created = client.post(
        "/api/api-keys", json={"label": label, "role": role}, headers=admin_headers
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == role
    return {"Authorization": f"Bearer {created.json()['token']}"}


@pytest.fixture
def stocked(client, auth_headers, inventory_action):
    admin_headers, _ = auth_headers
    client.post(
        "/api/locations",
        json={"id": "VAN", "name": "Van", "address": "Truck"},
        headers=admin_headers,
    )
    client.post(
        "/api/bins",
        json={"id": "B1", "name": "Cones", "location_id": "VAN"},
        headers=admin_headers,
    )
    item = client.post(
        "/api/items",
        json={"name": "Agility cone", "category": "Field"},
        headers=admin_headers,
    ).json()
    adj = client.post(
        "/api/bins/B1/adjust",
        json={
            "item_id": item["id"],
            "change_amount": 12,
            "action_id": inventory_action,
        },
        headers=admin_headers,
    )
    assert adj.status_code == 200
    return item


def test_viewer_can_read(client, auth_headers, stocked):
    admin_headers, _ = auth_headers
    viewer = _make_key(client, admin_headers)
    for path in (
        "/api/bins",
        "/api/bins/B1",
        "/api/items",
        "/api/locations",
        "/api/actions",
        "/api/logs",
        "/api/search/items?q=cone",
        "/api/api-keys/me",
    ):
        assert client.get(path, headers=viewer).status_code == 200, path


def test_viewer_cannot_adjust_inventory(
    client, db_session, auth_headers, stocked, inventory_action
):
    admin_headers, _ = auth_headers
    viewer = _make_key(client, admin_headers)
    before_logs = db_session.query(InventoryLog).count()

    for change in (-3, 5):
        denied = client.post(
            "/api/bins/B1/adjust",
            json={
                "item_id": stocked["id"],
                "change_amount": change,
                "action_id": inventory_action,
            },
            headers=viewer,
        )
        assert denied.status_code == 403
        assert "Read-only" in denied.json()["detail"]

    db_session.expire_all()
    qty = db_session.query(BinContent).filter(BinContent.bin_id == "B1").one().quantity
    assert qty == 12
    assert db_session.query(InventoryLog).count() == before_logs


def test_viewer_blocked_on_every_write_route(client, auth_headers, stocked):
    """Walk every registered non-GET route and confirm a viewer key is refused."""
    admin_headers, _ = auth_headers
    viewer = _make_key(client, admin_headers)
    # Public routes (no login): sign-in, forgot password, accepting an invite,
    # first-admin bootstrap (covered by test_register_bootstrap.py).
    public = {
        "/api/auth/login",
        "/api/auth/forgot-password",
        "/api/auth/invite",
        "/api/auth/invite/accept",
        "/api/auth/register",
    }

    checked = 0
    for route in app.routes:
        methods = getattr(route, "methods", None) or set()
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or path in public:
            continue
        for method in methods - READ_ONLY:
            url = (
                path.replace("{bin_id}", "B1")
                .replace("{item_id}", stocked["id"])
                .replace("{location_id}", "VAN")
                .replace("{action_id}", "RESTOCK")
                .replace("{user_id}", "00000000-0000-0000-0000-000000000000")
                .replace("{key_id}", "00000000-0000-0000-0000-000000000000")
            )
            resp = client.request(method, url, json={}, headers=viewer)
            assert resp.status_code == 403, f"{method} {path} -> {resp.status_code}"
            checked += 1
    assert checked >= 15

    # Nothing changed.
    assert (
        client.get("/api/bins/B1", headers=admin_headers).json()["contents"][0][
            "quantity"
        ]
        == 12
    )
    assert any(
        b["id"] == "B1" for b in client.get("/api/bins", headers=admin_headers).json()
    )


def test_operator_key_can_still_adjust(client, auth_headers, stocked, inventory_action):
    admin_headers, _ = auth_headers
    operator = _make_key(client, admin_headers, role="operator", label="Coach phone")
    ok = client.post(
        "/api/bins/B1/adjust",
        json={
            "item_id": stocked["id"],
            "change_amount": -1,
            "action_id": inventory_action,
        },
        headers=operator,
    )
    assert ok.status_code == 200


def test_unknown_role_rejected(client, auth_headers):
    admin_headers, _ = auth_headers
    resp = client.post(
        "/api/api-keys", json={"label": "x", "role": "superuser"}, headers=admin_headers
    )
    assert resp.status_code == 422
