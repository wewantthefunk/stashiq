from app.auth import hash_password
from app.models import User


def _login(client, email: str, password: str):
    return client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )


def test_change_password(client, db_session):
    user = User(
        username="coach@example.com",
        password_hash=hash_password("oldpass1"),
        role="operator",
        password_set=True,
    )
    db_session.add(user)
    db_session.commit()

    login = _login(client, "coach@example.com", "oldpass1")
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    bad = client.post(
        "/api/auth/change-password",
        json={"current_password": "wrong", "new_password": "newpass9"},
        headers=headers,
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/auth/change-password",
        json={"current_password": "oldpass1", "new_password": "newpass9"},
        headers=headers,
    )
    assert ok.status_code == 204

    assert _login(client, "coach@example.com", "oldpass1").status_code == 401
    assert _login(client, "coach@example.com", "newpass9").status_code == 200


def _add_user(db_session, email: str, **fields) -> User:
    user = User(
        username=email,
        password_hash=hash_password("remember1"),
        role=fields.pop("role", "operator"),
        password_set=fields.pop("password_set", True),
        **fields,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _forgot(client, email: str):
    response = client.post("/api/auth/forgot-password", json={"email": email})
    assert response.status_code == 200
    assert "account exists" in response.json()["message"].lower()
    assert set(response.json().keys()) == {"message"}


def _fake_smtp(monkeypatch) -> list[dict]:
    sent: list[dict] = []
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setattr(
        "app.routers.auth.send_password_reset_email",
        lambda **kwargs: sent.append(kwargs) or True,
    )
    return sent


def test_forgot_password_without_smtp_changes_nothing(client, db_session, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    user = _add_user(db_session, "idle@example.com")

    _forgot(client, "idle@example.com")

    db_session.refresh(user)
    assert user.invite_token is None
    assert _login(client, "idle@example.com", "remember1").status_code == 200


def test_forgot_password_without_smtp_keeps_pending_invite(
    client, db_session, monkeypatch
):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    user = _add_user(
        db_session,
        "pending@example.com",
        password_set=False,
        invite_token="invite-an-admin-shared",
    )

    _forgot(client, "pending@example.com")

    db_session.refresh(user)
    assert user.invite_token == "invite-an-admin-shared"


def test_forgot_password_keeps_old_password_until_link_is_used(
    client, db_session, monkeypatch
):
    sent = _fake_smtp(monkeypatch)
    user = _add_user(db_session, "forgetful@example.com")

    _forgot(client, "forgetful@example.com")

    db_session.refresh(user)
    assert user.password_set is True
    assert sent[0]["to_email"] == "forgetful@example.com"
    token = sent[0]["reset_url"].split("token=")[-1]
    assert _login(client, "forgetful@example.com", "remember1").status_code == 200

    accept = client.post(
        "/api/auth/invite/accept",
        json={"token": token, "password": "freshpass1"},
    )
    assert accept.status_code == 200
    assert _login(client, "forgetful@example.com", "remember1").status_code == 401
    assert _login(client, "forgetful@example.com", "freshpass1").status_code == 200

    reused = client.post(
        "/api/auth/invite/accept",
        json={"token": token, "password": "another99"},
    )
    assert reused.status_code == 400


def test_changing_password_cancels_reset_link(client, db_session, monkeypatch):
    sent = _fake_smtp(monkeypatch)
    _add_user(db_session, "coach3@example.com")
    _forgot(client, "coach3@example.com")
    token = sent[0]["reset_url"].split("token=")[-1]

    login = _login(client, "coach3@example.com", "remember1").json()["access_token"]
    changed = client.post(
        "/api/auth/change-password",
        json={"current_password": "remember1", "new_password": "newpass9"},
        headers={"Authorization": f"Bearer {login}"},
    )
    assert changed.status_code == 204
    accept = client.post(
        "/api/auth/invite/accept",
        json={"token": token, "password": "freshpass1"},
    )
    assert accept.status_code == 400


def test_forgot_password_unknown_email_same_message(client, db_session):
    response = client.post(
        "/api/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert response.status_code == 200
    assert "account exists" in response.json()["message"].lower()
    assert set(response.json().keys()) == {"message"}
