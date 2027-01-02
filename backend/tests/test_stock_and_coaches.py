import pytest


def _mcp(client, token, tool, **arguments):
    r = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    result = r.json()["result"]
    assert result["isError"] is False, result
    return result["structuredContent"]


@pytest.fixture
def w(client, auth_headers, inventory_action):
    h, _ = auth_headers

    def post(path, body):
        r = client.post(path, json=body, headers=h)
        assert r.status_code < 300, r.text
        return r.json() if r.content else None

    post("/api/bins", {"id": "B1", "name": "Shelf"})
    post("/api/bins", {"id": "B2", "name": "Closet"})
    ball = post("/api/items", {"name": "Ball", "category": "Balls"})["id"]
    cone = post("/api/items", {"name": "Cone", "category": "Field"})["id"]
    for b, n in (("B1", 6), ("B2", 4)):
        post(
            f"/api/bins/{b}/adjust",
            {"item_id": ball, "change_amount": n, "action_id": inventory_action},
        )
    coach = post("/api/coaches", {"name": "Sam Lee"})["id"]
    token = post("/api/api-keys", {"label": "agent", "role": "viewer"})["token"]

    def level(item=ball):
        return next(
            x
            for x in client.get("/api/stock", headers=h).json()
            if x["item"]["id"] == item
        )

    def thresholds(lo, target=None, item=ball):
        return client.put(
            f"/api/stock/{item}/thresholds",
            json={"min_quantity": lo, "target_quantity": target},
            headers=h,
        )

    return dict(
        h=h,
        post=post,
        ball=ball,
        cone=cone,
        coach=coach,
        token=token,
        level=level,
        thresholds=thresholds,
    )


def _line(item, n):
    return [{"item_id": item, "quantity": n}]


def _src(b, item, n):
    return [{"item_id": item, "quantity": n, "from_bin_id": b}]


def test_coach_ids_and_duplicates(client, w):
    assert w["coach"] == "COACH-1"
    assert (
        client.post(
            "/api/coaches", json={"name": "sam lee"}, headers=w["h"]
        ).status_code
        == 409
    )
    assert (
        client.post("/api/coaches", json={"name": "  "}, headers=w["h"]).status_code
        == 422
    )
    w["post"](f"/api/coaches/{w['coach']}/issue", {"items": _line(w["ball"], 1)})
    w["post"](
        f"/api/coaches/{w['coach']}/return",
        {"to_bin_id": "B1", "items": _line(w["ball"], 1)},
    )
    assert client.delete(f"/api/bins/{w['coach']}", headers=w["h"]).status_code == 204
    assert w["post"]("/api/coaches", {"name": "Ana"})["id"] == "COACH-2"


def test_issue_and_return(client, w):
    url = f"/api/coaches/{w['coach']}"
    w["post"](
        f"{url}/issue", {"items": _src("B1", w["ball"], 3) + _src("B2", w["ball"], 2)}
    )
    lv = w["level"]()
    assert (lv["available"], lv["with_coaches"]) == (5, 5)

    # Transfers are counted once by the existing check-out report.
    out = _mcp(client, w["token"], "outstanding_checkouts")["outstanding"]
    assert [(o["checked_out"], o["still_out"]) for o in out] == [(5, 5)]

    totals = _mcp(client, w["token"], "inventory_totals")["items"][0]
    assert (totals["total_quantity"], totals["with_coaches_quantity"]) == (5, 5)
    coaches = _mcp(client, w["token"], "list_coaches", name="sam")["coaches"]
    assert coaches[0]["equipment"][0]["quantity"] == 5
    assert _mcp(client, w["token"], "list_bins", bin_type="coach")["count"] == 1

    w["post"](f"{url}/return", {"to_bin_id": "B2", "items": _line(w["ball"], 5)})
    lv = w["level"]()
    assert (lv["available"], lv["with_coaches"]) == (10, 0)
    assert _mcp(client, w["token"], "outstanding_checkouts")["count"] == 0


def test_failed_transfer_changes_nothing(client, w):
    url = f"/api/coaches/{w['coach']}/issue"
    body = {"items": _src("B1", w["ball"], 2) + _src("B1", w["cone"], 1)}
    assert client.post(url, json=body, headers=w["h"]).status_code == 400
    assert w["level"]()["available"] == 10
    body = {"items": _src(w["coach"], w["ball"], 1)}
    assert client.post(url, json=body, headers=w["h"]).status_code == 400
    body = {"items": _src("B1", w["ball"], 1) * 2}
    assert client.post(url, json=body, headers=w["h"]).status_code == 422


def test_previously_issued_leaves_storage_alone(w):
    w["post"](f"/api/coaches/{w['coach']}/issue", {"items": _line(w["ball"], 3)})
    lv = w["level"]()
    assert (lv["available"], lv["with_coaches"]) == (10, 3)


def test_thresholds_and_status(client, w):
    assert w["level"]()["status"] is None
    assert w["thresholds"](5, 5).status_code == 400
    assert w["thresholds"](9).json()["status"] == "stocked"
    lv = w["thresholds"](10, 25).json()
    assert (lv["status"], lv["suggested_order_quantity"]) == ("low", 15)
    assert w["thresholds"](0, item=w["cone"]).json()["status"] == "out"

    report = _mcp(client, w["token"], "stock_status", needs_order_only=True)
    assert [i["status"] for i in report["items"]] == ["out", "low"]
    assert (
        client.delete(f"/api/stock/{w['cone']}/thresholds", headers=w["h"]).json()[
            "status"
        ]
        is None
    )


def test_order_lifecycle(client, w, inventory_action):
    w["thresholds"](10, 20)
    url = f"/api/stock/{w['ball']}/order"
    lv = w["post"](url, {"quantity": 10, "note": "PO 7"})
    assert lv["status"] == "on_order" and not lv["needs_order"]
    assert lv["order"]["ordered_by"] == "coach1@example.com"
    assert client.post(url, json={"quantity": 10}, headers=w["h"]).status_code == 409
    assert (
        client.delete(f"/api/stock/{w['ball']}/thresholds", headers=w["h"]).status_code
        == 409
    )
    assert _mcp(client, w["token"], "stock_status", needs_order_only=True)["count"] == 0
    assert (
        _mcp(client, w["token"], "stock_status")["items"][0]["on_order"]["quantity"]
        == 10
    )

    recv = {
        "bin_id": w["coach"],
        "quantity": 4,
        "action_id": inventory_action,
        "close_order": False,
    }
    assert client.post(f"{url}/receive", json=recv, headers=w["h"]).status_code == 400
    lv = w["post"](f"{url}/receive", {**recv, "bin_id": "B1"})
    assert (lv["available"], lv["order"]["quantity"]) == (14, 6)
    lv = w["post"](f"{url}/receive", {**recv, "bin_id": "B1", "quantity": 6})
    assert (lv["available"], lv["status"], lv["order"]) == (20, "stocked", None)
    assert (
        client.post(
            f"{url}/receive", json={**recv, "bin_id": "B1"}, headers=w["h"]
        ).status_code
        == 409
    )

    w["post"](url, {"quantity": 1})
    assert client.delete(url, headers=w["h"]).json()["order"] is None


def test_viewer_cannot_write(client, w):
    v = {"Authorization": f"Bearer {w['token']}"}
    assert client.get("/api/stock", headers=v).status_code == 200
    assert client.post("/api/coaches", json={"name": "X"}, headers=v).status_code == 403
    assert (
        client.put(
            f"/api/stock/{w['ball']}/thresholds", json={"min_quantity": 1}, headers=v
        ).status_code
        == 403
    )


def test_write_off(client, w, inventory_action):
    url = f"/api/coaches/{w['coach']}"
    w["post"](f"{url}/issue", {"items": _src("B1", w["ball"], 2)})
    bad = {"action_id": "CHECKOUT", "items": _line(w["ball"], 1)}
    assert client.post(f"{url}/remove", json=bad, headers=w["h"]).status_code == 400
    w["post"](
        f"{url}/remove", {"action_id": inventory_action, "items": _line(w["ball"], 2)}
    )
    lv = w["level"]()
    assert (lv["available"], lv["with_coaches"]) == (8, 0)
