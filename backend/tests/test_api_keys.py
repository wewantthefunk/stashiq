from app.auth import hash_password
from app.models import User


def test_create_list_revoke_api_key(client, db_session, auth_headers):
    admin_headers, _ = auth_headers

    created = client.post(
        "/api/api-keys",
        json={"label": "Equipment agent", "role": "operator"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["label"] == "Equipment agent"
    assert body["token"].startswith("stiq_")
    assert "token" not in {k for k in body if k == "token"} or body["token"]
    token = body["token"]
    assert token not in body.get("key_prefix", "")

    listed = client.get("/api/api-keys", headers=admin_headers)
    assert listed.status_code == 200
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["id"] == body["id"]
    assert "token" not in rows[0]

    key_headers = {"Authorization": f"Bearer {token}"}
    bins = client.get("/api/bins", headers=key_headers)
    assert bins.status_code == 200

    me_user = client.get("/api/auth/me", headers=key_headers)
    assert me_user.status_code == 403

    key_profile = client.get("/api/api-keys/me", headers=key_headers)
    assert key_profile.status_code == 200
    assert key_profile.json()["label"] == "Equipment agent"

    revoked = client.delete(f"/api/api-keys/{body['id']}", headers=admin_headers)
    assert revoked.status_code == 204

    after = client.get("/api/bins", headers=key_headers)
    assert after.status_code == 401


def test_operator_api_key_cannot_create_item(client, auth_headers):
    admin_headers, _ = auth_headers
    created = client.post(
        "/api/api-keys",
        json={"label": "Readonly-ish", "role": "operator"},
        headers=admin_headers,
    )
    token = created.json()["token"]
    key_headers = {"Authorization": f"Bearer {token}"}

    denied = client.post(
        "/api/items",
        json={"name": "Ball", "category": "Sports"},
        headers=key_headers,
    )
    assert denied.status_code == 403


def test_api_key_inventory_adjust_logged(
    client, db_session, auth_headers, inventory_action
):
    admin_headers, _ = auth_headers

    client.post(
        "/api/bins",
        json={"id": "B1", "name": "Bin 1"},
        headers=admin_headers,
    )
    item_resp = client.post(
        "/api/items",
        json={"name": "Cone", "category": "Sports"},
        headers=admin_headers,
    )
    item_id = item_resp.json()["id"]

    key_resp = client.post(
        "/api/api-keys",
        json={"label": "Agent", "role": "operator"},
        headers=admin_headers,
    )
    token = key_resp.json()["token"]
    key_headers = {"Authorization": f"Bearer {token}"}

    adjust = client.post(
        "/api/bins/B1/adjust",
        json={
            "item_id": item_id,
            "change_amount": 3,
            "action_id": inventory_action,
        },
        headers=key_headers,
    )
    assert adjust.status_code == 200

    logs = client.get("/api/logs", headers=admin_headers)
    assert logs.status_code == 200
    entry = logs.json()[0]
    assert entry["api_key_id"] == key_resp.json()["id"]
    assert entry["user_id"] is None
    assert "API key · Agent" in entry["username"]


def test_non_admin_cannot_manage_api_keys(client, db_session):
    user = User(
        username="op@example.com",
        password_hash=hash_password("secret123"),
        role="operator",
        password_set=True,
    )
    db_session.add(user)
    db_session.commit()

    login = client.post(
        "/api/auth/login",
        data={"username": "op@example.com", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    denied = client.post(
        "/api/api-keys",
        json={"label": "Nope", "role": "operator"},
        headers=headers,
    )
    assert denied.status_code == 403
