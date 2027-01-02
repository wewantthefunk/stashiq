"""Read-only MCP connector."""

import pytest

from app.models import BinContent, InventoryLog


def _key(client, admin_headers, role="viewer"):
    resp = client.post(
        "/api/api-keys",
        json={"label": f"mcp-{role}", "role": role},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    return resp.json()["token"]


def _rpc(client, token, method, params=None, msg_id=1, via_path=False):
    body = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        body["params"] = params
    headers = {"Accept": "application/json, text/event-stream"}
    if via_path:
        return client.post(f"/mcp/k/{token}", json=body, headers=headers)
    headers["Authorization"] = f"Bearer {token}"
    return client.post("/mcp", json=body, headers=headers)


def _call(client, token, name, arguments=None):
    resp = _rpc(
        client, token, "tools/call", {"name": name, "arguments": arguments or {}}
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()["result"]
    assert result["isError"] is False, result
    return result["structuredContent"]


@pytest.fixture
def world(client, auth_headers):
    admin, _ = auth_headers
    for action in (
        {"id": "RESTOCK", "name": "Restock"},
        {"id": "CHECKOUT", "name": "Checked out for class"},
        {"id": "CHECKIN", "name": "Checked back in"},
    ):
        assert (
            client.post("/api/actions", json=action, headers=admin).status_code == 201
        )
    client.post(
        "/api/locations",
        json={"id": "VAN", "name": "Van", "address": "Truck"},
        headers=admin,
    )
    client.post(
        "/api/locations",
        json={"id": "UNIT", "name": "Storage unit", "address": "Bel Air"},
        headers=admin,
    )
    client.post(
        "/api/bins",
        json={"id": "B1", "name": "Cones", "location_id": "VAN"},
        headers=admin,
    )
    client.post(
        "/api/bins",
        json={"id": "B2", "name": "Spares", "location_id": "UNIT"},
        headers=admin,
    )
    cone = client.post(
        "/api/items", json={"name": "Agility cone", "category": "Field"}, headers=admin
    ).json()
    ball = client.post(
        "/api/items", json={"name": "Soccer ball", "category": "Balls"}, headers=admin
    ).json()

    def adjust(bin_id, item, amount, action):
        r = client.post(
            f"/api/bins/{bin_id}/adjust",
            json={"item_id": item["id"], "change_amount": amount, "action_id": action},
            headers=admin,
        )
        assert r.status_code == 200, r.text

    adjust("B1", cone, 20, "RESTOCK")
    adjust("B2", cone, 10, "RESTOCK")
    adjust("B1", ball, 6, "RESTOCK")
    adjust("B1", ball, -4, "CHECKOUT")
    adjust("B1", ball, 1, "CHECKIN")
    return {"admin": admin, "cone": cone, "ball": ball, "token": _key(client, admin)}


def test_handshake_and_tool_list(client, world):
    token = world["token"]
    init = _rpc(
        client,
        token,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "t", "version": "1"},
        },
    )
    assert init.status_code == 200
    body = init.json()["result"]
    assert body["protocolVersion"] == "2025-06-18"
    assert body["capabilities"] == {"tools": {"listChanged": False}}

    note = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert note.status_code == 202

    tools = _rpc(client, token, "tools/list").json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {
        "list_locations",
        "list_bins",
        "get_bin",
        "list_items",
        "search_items",
        "inventory_totals",
        "list_actions",
        "inventory_history",
        "outstanding_checkouts",
        "stock_status",
        "list_coaches",
    }
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    # No tool name suggests a write.
    assert not any(
        w in n for n in names for w in ("adjust", "create", "update", "delete", "set_")
    )


def test_unknown_protocol_version_falls_back(client, world):
    r = _rpc(client, world["token"], "initialize", {"protocolVersion": "1999-01-01"})
    assert r.json()["result"]["protocolVersion"] == "2025-06-18"


def test_key_in_path_works(client, world):
    r = _rpc(client, world["token"], "tools/list", via_path=True)
    assert r.status_code == 200
    assert len(r.json()["result"]["tools"]) == 11


def test_auth_rules(client, world, auth_headers):
    admin = world["admin"]
    # No key
    assert (
        client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}
        ).status_code
        == 401
    )
    # Bad key
    assert _rpc(client, "stiq_nope", "ping").status_code == 401
    # Login JWT refused
    jwt = admin["Authorization"].split()[1]
    assert _rpc(client, jwt, "ping").status_code == 401
    # Operator and admin keys refused: only viewer keys may use the connector
    assert _rpc(client, _key(client, admin, "operator"), "ping").status_code == 403
    assert _rpc(client, _key(client, admin, "admin"), "ping").status_code == 403
    # Revoked viewer key refused
    created = client.post(
        "/api/api-keys", json={"label": "old", "role": "viewer"}, headers=admin
    ).json()
    client.delete(f"/api/api-keys/{created['id']}", headers=admin)
    assert _rpc(client, created["token"], "ping").status_code == 401
    # Valid viewer key OK
    assert _rpc(client, world["token"], "ping").json()["result"] == {}


def test_get_is_not_a_stream(client, world):
    r = client.get("/mcp", headers={"Authorization": f"Bearer {world['token']}"})
    assert r.status_code == 405


def test_locations_bins_items(client, world):
    t = world["token"]
    locs = _call(client, t, "list_locations")
    assert {l["id"]: l["bin_count"] for l in locs["locations"]} == {"UNIT": 1, "VAN": 1}

    bins = _call(client, t, "list_bins", {"location_id": "VAN"})
    assert bins["count"] == 1
    contents = {c["name"]: c["quantity"] for c in bins["bins"][0]["contents"]}
    assert contents == {"Agility cone": 20, "Soccer ball": 3}

    b = _call(client, t, "get_bin", {"bin_id": "B2"})
    assert b["location"]["name"] == "Storage unit"

    items = _call(client, t, "list_items", {"category": "balls"})
    assert [i["name"] for i in items["items"]] == ["Soccer ball"]

    found = _call(client, t, "search_items", {"query": "agilty"})  # typo
    assert {r["bin_id"] for r in found["results"]} == {"B1", "B2"}


def test_totals(client, world):
    totals = _call(client, world["token"], "inventory_totals")
    by_name = {i["name"]: i for i in totals["items"]}
    assert by_name["Agility cone"]["total_quantity"] == 30
    assert by_name["Agility cone"]["by_location"] == {"Van": 20, "Storage unit": 10}
    assert by_name["Soccer ball"]["total_quantity"] == 3


def test_history_filters(client, world):
    t = world["token"]
    hist = _call(client, t, "inventory_history", {"item_id": world["ball"]["id"]})
    assert [e["action_id"] for e in hist["entries"]] == [
        "CHECKIN",
        "CHECKOUT",
        "RESTOCK",
    ]
    only_out = _call(client, t, "inventory_history", {"action_ids": ["CHECKOUT"]})
    assert only_out["count"] == 1 and only_out["entries"][0]["change_amount"] == -4
    future = _call(client, t, "inventory_history", {"from_date": "2999-01-01"})
    assert future["count"] == 0
    limited = _call(client, t, "inventory_history", {"limit": 2})
    assert limited["count"] == 2 and limited["truncated"] is True


def test_outstanding_checkouts(client, world):
    out = _call(client, world["token"], "outstanding_checkouts")
    assert out["action_ids_were_guessed"] is True
    assert out["checkout_action_ids"] == ["CHECKOUT"]
    assert out["count"] == 1
    row = out["outstanding"][0]
    assert row["item_name"] == "Soccer ball"
    assert (row["checked_out"], row["checked_in"], row["still_out"]) == (4, 1, 3)
    assert row["checked_out_from"] == [
        {"bin_id": "B1", "bin_name": "Cones", "quantity": 4}
    ]


def test_returns_to_a_different_bin_still_count(client, world):
    admin, ball = world["admin"], world["ball"]
    # Return the 3 missing balls to the storage-unit bin, not the bin they left.
    r = client.post(
        "/api/bins/B2/adjust",
        json={"item_id": ball["id"], "change_amount": 3, "action_id": "CHECKIN"},
        headers=admin,
    )
    assert r.status_code == 200
    out = _call(client, world["token"], "outstanding_checkouts")
    assert out["count"] == 0


def test_bad_arguments_are_tool_errors(client, world):
    r = _rpc(
        client,
        world["token"],
        "tools/call",
        {"name": "inventory_history", "arguments": {"from_date": "soon"}},
    )
    assert r.json()["result"]["isError"] is True
    r = _rpc(
        client,
        world["token"],
        "tools/call",
        {"name": "adjust_inventory", "arguments": {}},
    )
    assert r.json()["error"]["code"] == -32602
    r = _rpc(client, world["token"], "resources/write")
    assert r.json()["error"]["code"] == -32601


def test_tools_never_change_data(client, db_session, world):
    db_session.expire_all()
    before = (
        sorted(
            (c.bin_id, str(c.item_id), c.quantity)
            for c in db_session.query(BinContent).all()
        ),
        db_session.query(InventoryLog).count(),
    )
    t = world["token"]
    for name, args in (
        ("list_locations", {}),
        ("list_bins", {}),
        ("get_bin", {"bin_id": "B1"}),
        ("list_items", {}),
        ("search_items", {"query": "ball"}),
        ("inventory_totals", {"include_zero": True}),
        ("list_actions", {}),
        ("inventory_history", {}),
        ("outstanding_checkouts", {}),
        ("stock_status", {}),
        ("list_coaches", {}),
    ):
        _call(client, t, name, args)
    db_session.expire_all()
    after = (
        sorted(
            (c.bin_id, str(c.item_id), c.quantity)
            for c in db_session.query(BinContent).all()
        ),
        db_session.query(InventoryLog).count(),
    )
    assert before == after
