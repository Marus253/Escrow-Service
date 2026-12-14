from fastapi.testclient import TestClient


PASSWORD = "a-strong-password-123"


def register(client: TestClient, *, email: str, phone: str, role: str = "BUYER") -> dict:
    response = client.post(
        "/auth/register",
        json={
            "full_name": email.split("@")[0],
            "email": email,
            "phone": phone,
            "role": role,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def token_for(client: TestClient, email: str) -> str:
    response = client.post(
        "/auth/token",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth(token: str, *, idempotency_key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def test_sensitive_endpoints_require_authentication(client: TestClient):
    for path in ("/users/me", "/balances", "/transactions"):
        response = client.get(path)
        assert response.status_code == 401, (path, response.text)


def test_user_response_does_not_expose_password_hash(client: TestClient):
    user = register(
        client,
        email="private-user@example.com",
        phone="+243000000101",
    )
    token = token_for(client, "private-user@example.com")

    response = client.get("/users/me", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]
    assert "password" not in response.json()
    assert "password_hash" not in response.json()


def test_user_cannot_read_another_users_transaction(client: TestClient):
    buyer = register(
        client,
        email="security-buyer@example.com",
        phone="+243000000102",
    )
    seller = register(
        client,
        email="security-seller@example.com",
        phone="+243000000103",
        role="SELLER",
    )
    outsider = register(
        client,
        email="security-outsider@example.com",
        phone="+243000000104",
    )
    buyer_token = token_for(client, "security-buyer@example.com")
    outsider_token = token_for(client, "security-outsider@example.com")

    transaction = client.post(
        "/transactions",
        json={"seller_id": seller["id"], "currency": "USD", "amount_minor": 100},
        headers=auth(buyer_token, idempotency_key="security-create-001"),
    )
    assert transaction.status_code == 201, transaction.text
    transaction_id = transaction.json()["id"]

    response = client.get(
        f"/transactions/{transaction_id}",
        headers=auth(outsider_token),
    )

    assert response.status_code == 403
    assert outsider["id"] != buyer["id"]


def test_transaction_input_rejects_non_positive_amount_and_unknown_fields(client: TestClient):
    buyer = register(
        client,
        email="validation-buyer@example.com",
        phone="+243000000105",
    )
    seller = register(
        client,
        email="validation-seller@example.com",
        phone="+243000000106",
        role="SELLER",
    )
    buyer_token = token_for(client, "validation-buyer@example.com")

    for amount in (0, -1):
        response = client.post(
            "/transactions",
            json={
                "seller_id": seller["id"],
                "currency": "USD",
                "amount_minor": amount,
            },
            headers=auth(buyer_token),
        )
        assert response.status_code == 422, (amount, response.text)

    response = client.post(
        "/transactions",
        json={
            "seller_id": seller["id"],
            "currency": "USD",
            "amount_minor": 100,
            "is_admin": True,
        },
        headers=auth(buyer_token),
    )
    assert response.status_code == 422


def test_invalid_bearer_token_is_rejected(client: TestClient):
    response = client.get(
        "/balances",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )

    assert response.status_code == 401
