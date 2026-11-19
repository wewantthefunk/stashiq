from app.auth import hash_password
from app.models import User


def test_search_finds_bins_with_matching_item(client, db_session, inventory_action):
    admin = User(
        username="searchadmin",
        password_hash=hash_password("secret123"),
        role="admin",
    )
    db_session.add(admin)
    db_session.commit()

    login = client.post(
        "/api/auth/login",
        data={"username": "searchadmin", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    client.post("/api/bins", json={"id": "B1", "name": "Van"}, headers=headers)
    client.post("/api/bins", json={"id": "B2", "name": "Gym"}, headers=headers)
    ball = client.post(
        "/api/items",
        json={"name": "Soccer ball", "category": "balls"},
        headers=headers,
    ).json()
    cone = client.post(
        "/api/items",
        json={"name": "Agility cone", "category": "agility"},
        headers=headers,
    ).json()

    client.post(
        f"/api/bins/B1/adjust",
        json={
            "item_id": ball["id"],
            "change_amount": 5,
            "action_id": inventory_action,
        },
        headers=headers,
    )
    client.post(
        f"/api/bins/B2/adjust",
        json={
            "item_id": ball["id"],
            "change_amount": 12,
            "action_id": inventory_action,
        },
        headers=headers,
    )
    client.post(
        f"/api/bins/B1/adjust",
        json={
            "item_id": cone["id"],
            "change_amount": 3,
            "action_id": inventory_action,
        },
        headers=headers,
    )

    response = client.get("/api/search/items?q=soccer", headers=headers)
    assert response.status_code == 200
    hits = response.json()
    assert len(hits) == 2
    assert {h["bin_id"] for h in hits} == {"B1", "B2"}
    assert all(h["item"]["name"] == "Soccer ball" for h in hits)
    by_bin = {h["bin_id"]: h["quantity"] for h in hits}
    assert by_bin["B1"] == 5
    assert by_bin["B2"] == 12


def test_search_matches_reordered_words_and_punctuation(
    client, db_session, inventory_action
):
    admin = User(
        username="fuzzyadmin",
        password_hash=hash_password("secret123"),
        role="admin",
    )
    db_session.add(admin)
    db_session.commit()

    login = client.post(
        "/api/auth/login",
        data={"username": "fuzzyadmin", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    client.post("/api/bins", json={"id": "B1", "name": "Van"}, headers=headers)
    ball = client.post(
        "/api/items",
        json={"name": "Ball - Soccer", "category": "balls"},
        headers=headers,
    ).json()
    client.post(
        "/api/bins/B1/adjust",
        json={
            "item_id": ball["id"],
            "change_amount": 2,
            "action_id": inventory_action,
        },
        headers=headers,
    )

    response = client.get("/api/search/items?q=soccer+ball", headers=headers)
    assert response.status_code == 200
    hits = response.json()
    assert len(hits) == 1
    assert hits[0]["item"]["name"] == "Ball - Soccer"

    empty = client.get("/api/search/items?q=ball+tennis", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == []

    typo = client.get("/api/search/items?q=sccer", headers=headers)
    assert typo.status_code == 200
    assert len(typo.json()) == 1
    assert typo.json()[0]["item"]["name"] == "Ball - Soccer"


def test_search_exact_matches_before_fuzzy_sorted_by_bin(
    client, db_session, inventory_action
):
    admin = User(
        username="sortadmin",
        password_hash=hash_password("secret123"),
        role="admin",
    )
    db_session.add(admin)
    db_session.commit()

    login = client.post(
        "/api/auth/login",
        data={"username": "sortadmin", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    client.post("/api/bins", json={"id": "B1", "name": "Low bin"}, headers=headers)
    client.post("/api/bins", json={"id": "B2", "name": "High bin"}, headers=headers)
    soccer = client.post(
        "/api/items",
        json={"name": "Soccer Ball", "category": "balls"},
        headers=headers,
    ).json()
    football = client.post(
        "/api/items",
        json={"name": "Youth Football", "category": "balls"},
        headers=headers,
    ).json()

    client.post(
        "/api/bins/B1/adjust",
        json={
            "item_id": soccer["id"],
            "change_amount": 1,
            "action_id": inventory_action,
        },
        headers=headers,
    )
    client.post(
        "/api/bins/B2/adjust",
        json={
            "item_id": football["id"],
            "change_amount": 1,
            "action_id": inventory_action,
        },
        headers=headers,
    )

    response = client.get("/api/search/items?q=football", headers=headers)
    assert response.status_code == 200
    hits = response.json()
    assert len(hits) == 2
    assert hits[0]["item"]["name"] == "Youth Football"
    assert hits[0]["bin_id"] == "B2"
    assert hits[1]["item"]["name"] == "Soccer Ball"
    assert hits[1]["bin_id"] == "B1"
