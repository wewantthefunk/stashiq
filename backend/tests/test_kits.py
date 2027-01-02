import uuid


def test_kit_crud_and_issue(client, auth_headers, inventory_action):
    h, _ = auth_headers
    a, b = (
        client.post("/api/items", json={"name": n, "category": "C"}, headers=h).json()[
            "id"
        ]
        for n in ("Ball", "Cone")
    )
    body = {
        "name": "Coach Kit",
        "items": [{"item_id": b, "quantity": 4}, {"item_id": a, "quantity": 2}],
    }
    r = client.post("/api/kits", json=body, headers=h)
    assert r.status_code == 201, r.text
    kit = r.json()
    assert [l["item"]["name"] for l in kit["items"]] == ["Ball", "Cone"]
    assert (
        client.post(
            "/api/kits", json={**body, "name": "coach kit"}, headers=h
        ).status_code
        == 409
    )
    assert (
        client.post("/api/kits", json={"name": "X", "items": []}, headers=h).status_code
        == 422
    )
    bad = {"name": "X", "items": [{"item_id": str(uuid.uuid4()), "quantity": 1}]}
    assert client.post("/api/kits", json=bad, headers=h).status_code == 404

    url = f"/api/kits/{kit['id']}"
    r = client.put(
        url,
        json={"name": "Coach Kit", "items": [{"item_id": a, "quantity": 3}]},
        headers=h,
    )
    assert [(l["item"]["id"], l["quantity"]) for l in r.json()["items"]] == [(a, 3)]

    client.post("/api/bins", json={"id": "B1", "name": "Shelf"}, headers=h)
    client.post(
        "/api/bins/B1/adjust",
        json={"item_id": a, "change_amount": 5, "action_id": inventory_action},
        headers=h,
    )
    coach = client.post("/api/coaches", json={"name": "Sam"}, headers=h).json()["id"]
    r = client.post(
        f"/api/coaches/{coach}/issue",
        json={
            "kit_id": kit["id"],
            "items": [{"item_id": a, "quantity": 3, "from_bin_id": "B1"}],
        },
        headers=h,
    )
    assert r.status_code == 204, r.text
    logs = client.get("/api/logs", headers=h).json()
    assert {l["notes"] for l in logs[:2]} == {
        "Issued to Sam — Coach Kit",
        "Issued from Shelf (B1) — Coach Kit",
    }

    assert client.delete(url, headers=h).status_code == 204
    assert client.get("/api/kits", headers=h).json() == []
    assert (
        client.get(f"/api/bins/{coach}", headers=h).json()["contents"][0]["quantity"]
        == 3
    )
