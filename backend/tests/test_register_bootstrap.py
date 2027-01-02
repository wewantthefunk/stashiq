"""Public /api/auth/register may only create the first account."""


def test_first_admin_can_register(client):
    r = client.post(
        "/api/auth/register",
        json={
            "username": "owner@example.com",
            "password": "secret123",
            "role": "admin",
        },
    )
    assert r.status_code == 201


def test_register_closed_once_users_exist(client, auth_headers):
    r = client.post(
        "/api/auth/register",
        json={
            "username": "intruder@example.com",
            "password": "secret123",
            "role": "admin",
        },
    )
    assert r.status_code == 403
    login = client.post(
        "/api/auth/login",
        data={"username": "intruder@example.com", "password": "secret123"},
    )
    assert login.status_code == 401
