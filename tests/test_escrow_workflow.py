import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from starlette.testclient import TestClient

from app.models.transaction import AuditLog
from app.models.users import Balance, User


def register(
    client,
    *,
    full_name: str,
    email: str,
    phone: str,
    role: str,
) -> dict:
    response = client.post(
        "/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "phone": phone,
            "role": role,
            "password": "a-strong-password-123",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def token_for(client, email: str) -> str:
    response = client.post(
        "/auth/token",
        data={"username": email, "password": "a-strong-password-123"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth(token: str, key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if key is not None:
        headers["Idempotency-Key"] = key
    return headers


def test_dispute_refund_restores_locked_funds_is_idempotent_and_audited(client):
    register(
        client,
        full_name="Buyer One",
        email="buyer@example.com",
        phone="+243000000001",
        role="BUYER",
    )
    seller = register(
        client,
        full_name="Seller One",
        email="seller@example.com",
        phone="+243000000002",
        role="SELLER",
    )
    admin = register(
        client,
        full_name="Admin One",
        email="admin@example.com",
        phone="+243000000003",
        role="BUYER",
    )
    register(
        client,
        full_name="Buyer Two",
        email="outsider@example.com",
        phone="+243000000004",
        role="BUYER",
    )
    with client.app.state.test_session_factory() as db:
        db.scalar(select(User).where(User.id == admin["id"])).role = "ADMIN"
        db.commit()

    buyer_token = token_for(client, "buyer@example.com")
    seller_token = token_for(client, "seller@example.com")
    admin_token = token_for(client, "admin@example.com")
    outsider_token = token_for(client, "outsider@example.com")

    credit_payload = {"currency": "USD", "amount_minor": 10_000}
    credit = client.post(
        "/balances/demo-credit",
        json=credit_payload,
        headers=auth(buyer_token, "credit-buyer-0001"),
    )
    assert credit.status_code == 200
    repeated_credit = client.post(
        "/balances/demo-credit",
        json=credit_payload,
        headers=auth(buyer_token, "credit-buyer-0001"),
    )
    assert repeated_credit.status_code == 200
    changed_credit = client.post(
        "/balances/demo-credit",
        json={"currency": "USD", "amount_minor": 20_000},
        headers=auth(buyer_token, "credit-buyer-0001"),
    )
    assert changed_credit.status_code == 409

    transaction_payload = {
        "seller_id": seller["id"],
        "currency": "USD",
        "amount_minor": 4_000,
    }
    transaction = client.post(
        "/transactions",
        json=transaction_payload,
        headers=auth(buyer_token, "create-escrow-0001"),
    )
    assert transaction.status_code == 201
    transaction_id = transaction.json()["id"]
    repeated_create = client.post(
        "/transactions",
        json=transaction_payload,
        headers=auth(buyer_token, "create-escrow-0001"),
    )
    assert repeated_create.status_code == 201
    assert repeated_create.json()["id"] == transaction_id

    funded = client.post(
        f"/transactions/{transaction_id}/fund",
        headers=auth(buyer_token, "fund-escrow-0001"),
    )
    assert funded.status_code == 200
    assert funded.json()["status"] == "FUNDED"

    dispute_payload = {"reason": "The received item does not match the listing."}
    dispute = client.post(
        f"/transactions/{transaction_id}/dispute",
        json=dispute_payload,
        headers=auth(seller_token, "dispute-escrow-0001"),
    )
    assert dispute.status_code == 200
    assert dispute.json()["status"] == "DISPUTED"
    assert dispute.json()["mediator_id"] == admin["id"]
    assert dispute.json()["dispute_reason"] == dispute_payload["reason"]

    forbidden_resolution = client.post(
        f"/transactions/{transaction_id}/resolve",
        json={
            "decision": "REFUND",
            "reason": "The buyer's evidence supports a refund.",
        },
        headers=auth(buyer_token, "resolve-escrow-0001"),
    )
    assert forbidden_resolution.status_code == 403

    resolution_payload = {
        "decision": "REFUND",
        "reason": "The buyer's evidence supports a refund.",
    }
    resolution = client.post(
        f"/transactions/{transaction_id}/resolve",
        json=resolution_payload,
        headers=auth(admin_token, "resolve-escrow-0001"),
    )
    assert resolution.status_code == 200
    assert resolution.json()["status"] == "REFUNDED"
    repeated_resolution = client.post(
        f"/transactions/{transaction_id}/resolve",
        json=resolution_payload,
        headers=auth(admin_token, "resolve-escrow-0001"),
    )
    assert repeated_resolution.status_code == 200
    assert repeated_resolution.json() == resolution.json()

    balances = client.get("/balances", headers=auth(buyer_token)).json()
    usd_balance = next(balance for balance in balances if balance["currency"] == "USD")
    assert usd_balance["available_minor"] == 10_000
    assert usd_balance["locked_minor"] == 0

    with client.app.state.test_session_factory() as db:
        audit_actions = list(db.scalars(select(AuditLog.action)).all())
        actions = set(audit_actions)
    assert {
        "DEMO_CREDIT",
        "TRANSACTION_CREATED",
        "TRANSACTION_FUNDED",
        "TRANSACTION_DISPUTED",
        "DISPUTE_REFUND",
    }.issubset(actions)
    assert audit_actions.count("DEMO_CREDIT") == 1
    assert audit_actions.count("TRANSACTION_CREATED") == 1
    assert audit_actions.count("DISPUTE_REFUND") == 1

    logs_response = client.get(
        f"/transactions/{transaction_id}/logs",
        headers=auth(buyer_token),
    )
    assert logs_response.status_code == 200
    assert "DISPUTE_REFUND" in {entry["action"] for entry in logs_response.json()}
    hidden_logs = client.get(
        f"/transactions/{transaction_id}/logs",
        headers=auth(outsider_token),
    )
    assert hidden_logs.status_code == 403
    assert client.patch(
        f"/transactions/{transaction_id}/logs",
        headers=auth(buyer_token),
    ).status_code == 405


def test_delivery_release_transfers_minor_units_only_once(client):
    register(
        client,
        full_name="Buyer Two",
        email="buyer2@example.com",
        phone="+243000000005",
        role="BUYER",
    )
    seller = register(
        client,
        full_name="Seller Two",
        email="seller2@example.com",
        phone="+243000000006",
        role="SELLER",
    )
    buyer_token = token_for(client, "buyer2@example.com")
    seller_token = token_for(client, "seller2@example.com")

    client.post(
        "/balances/demo-credit",
        json={"currency": "CDF", "amount_minor": 1_500},
        headers=auth(buyer_token, "credit-buyer-0002"),
    )
    transaction_payload = {
        "seller_id": seller["id"],
        "currency": "CDF",
        "amount_minor": 1_000,
    }
    transaction = client.post(
        "/transactions",
        json=transaction_payload,
        headers=auth(buyer_token, "create-escrow-0002"),
    ).json()
    transaction_id = transaction["id"]

    missing_key = client.post(
        f"/transactions/{transaction_id}/fund",
        headers=auth(buyer_token),
    )
    assert missing_key.status_code == 422

    seller_cannot_fund = client.post(
        f"/transactions/{transaction_id}/fund",
        headers=auth(seller_token, "bad-fund-escrow-0002"),
    )
    assert seller_cannot_fund.status_code == 403
    premature_release = client.post(
        f"/transactions/{transaction_id}/release",
        headers=auth(buyer_token, "early-release-escrow-0002"),
    )
    assert premature_release.status_code == 409

    funded = client.post(
        f"/transactions/{transaction_id}/fund",
        headers=auth(buyer_token, "fund-escrow-0002"),
    )
    assert funded.status_code == 200
    delivery_payload = {
        "reference": "parcel-12345",
        "proof": "signed receipt",
    }
    delivered = client.post(
        f"/transactions/{transaction_id}/deliver",
        json=delivery_payload,
        headers=auth(seller_token, "deliver-escrow-0002"),
    )
    assert delivered.status_code == 200
    assert delivered.json()["status"] == "DELIVERED"
    changed_delivery = client.post(
        f"/transactions/{transaction_id}/deliver",
        json={**delivery_payload, "proof": "different proof"},
        headers=auth(seller_token, "deliver-escrow-0002"),
    )
    assert changed_delivery.status_code == 409

    released = client.post(
        f"/transactions/{transaction_id}/release",
        headers=auth(buyer_token, "release-escrow-0002"),
    )
    assert released.status_code == 200
    assert released.json()["status"] == "RELEASED"
    repeated_release = client.post(
        f"/transactions/{transaction_id}/release",
        headers=auth(buyer_token, "release-escrow-0002"),
    )
    assert repeated_release.status_code == 200
    assert repeated_release.json() == released.json()
    second_release = client.post(
        f"/transactions/{transaction_id}/release",
        headers=auth(buyer_token, "release-escrow-0003"),
    )
    assert second_release.status_code == 409

    seller_balances = client.get("/balances", headers=auth(seller_token)).json()
    cdf_balance = next(balance for balance in seller_balances if balance["currency"] == "CDF")
    assert cdf_balance["available_minor"] == 1_000
    assert cdf_balance["locked_minor"] == 0


def test_dispute_can_be_resolved_in_seller_favor(client):
    register(
        client,
        full_name="Buyer Release",
        email="buyer-release@example.com",
        phone="+243000000015",
        role="BUYER",
    )
    seller = register(
        client,
        full_name="Seller Release",
        email="seller-release@example.com",
        phone="+243000000016",
        role="SELLER",
    )
    admin = register(
        client,
        full_name="Admin Release",
        email="admin-release@example.com",
        phone="+243000000017",
        role="BUYER",
    )
    with client.app.state.test_session_factory() as db:
        db.scalar(select(User).where(User.id == admin["id"])).role = "ADMIN"
        db.commit()

    buyer_token = token_for(client, "buyer-release@example.com")
    seller_token = token_for(client, "seller-release@example.com")
    admin_token = token_for(client, "admin-release@example.com")
    client.post(
        "/balances/demo-credit",
        json={"currency": "USD", "amount_minor": 500},
        headers=auth(buyer_token, "credit-release-case-001"),
    )
    transaction = client.post(
        "/transactions",
        json={
            "seller_id": seller["id"],
            "currency": "USD",
            "amount_minor": 300,
        },
        headers=auth(buyer_token, "create-release-case-001"),
    ).json()
    transaction_id = transaction["id"]
    assert client.post(
        f"/transactions/{transaction_id}/fund",
        headers=auth(buyer_token, "fund-release-case-001"),
    ).status_code == 200
    assert client.post(
        f"/transactions/{transaction_id}/dispute",
        json={"reason": "The buyer disputes the completion of the work."},
        headers=auth(buyer_token, "dispute-release-case-001"),
    ).status_code == 200

    resolution = client.post(
        f"/transactions/{transaction_id}/resolve",
        json={
            "decision": "RELEASE",
            "reason": "The seller's delivery proof is sufficient.",
        },
        headers=auth(admin_token, "resolve-release-case-001"),
    )
    assert resolution.status_code == 200
    assert resolution.json()["status"] == "RELEASED"
    seller_balance = client.get("/balances", headers=auth(seller_token)).json()
    usd_balance = next(balance for balance in seller_balance if balance["currency"] == "USD")
    assert usd_balance["available_minor"] == 300


def test_cancel_is_terminal_and_does_not_move_funds(client):
    register(
        client,
        full_name="Buyer Three",
        email="buyer3@example.com",
        phone="+243000000007",
        role="BUYER",
    )
    seller = register(
        client,
        full_name="Seller Three",
        email="seller3@example.com",
        phone="+243000000008",
        role="SELLER",
    )
    buyer_token = token_for(client, "buyer3@example.com")
    client.post(
        "/balances/demo-credit",
        json={"currency": "USD", "amount_minor": 5_000},
        headers=auth(buyer_token, "credit-buyer-0003"),
    )
    transaction = client.post(
        "/transactions",
        json={
            "seller_id": seller["id"],
            "currency": "USD",
            "amount_minor": 1_000,
        },
        headers=auth(buyer_token, "create-escrow-0003"),
    ).json()

    cancelled = client.post(
        f"/transactions/{transaction['id']}/cancel",
        headers=auth(buyer_token, "cancel-escrow-0003"),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    balances = client.get("/balances", headers=auth(buyer_token)).json()
    usd_balance = next(balance for balance in balances if balance["currency"] == "USD")
    assert usd_balance["available_minor"] == 5_000
    assert usd_balance["locked_minor"] == 0


def test_registration_rejects_admin_escalation_unknown_fields_and_invalid_input(client):
    admin_escalation = client.post(
        "/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@example.com",
            "phone": "+243000000009",
            "role": "ADMIN",
            "password": "a-strong-password-123",
        },
    )
    assert admin_escalation.status_code == 422

    unknown_field = client.post(
        "/auth/register",
        json={
            "full_name": "Buyer Four",
            "email": "buyer4@example.com",
            "phone": "+243000000010",
            "role": "BUYER",
            "password": "a-strong-password-123",
            "is_admin": True,
        },
    )
    assert unknown_field.status_code == 422

    weak_password = client.post(
        "/auth/register",
        json={
            "full_name": "Buyer Five",
            "email": "buyer5@example.com",
            "phone": "+243000000011",
            "role": "BUYER",
            "password": "short",
        },
    )
    assert weak_password.status_code == 422

    blank_phone = client.post(
        "/auth/register",
        json={
            "full_name": "Buyer Six",
            "email": "buyer6@example.com",
            "phone": "      ",
            "role": "BUYER",
            "password": "a-strong-password-123",
        },
    )
    assert blank_phone.status_code == 422


def test_health_checks_database_connection(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL", "").startswith("postgresql"),
    reason="Requires the isolated PostgreSQL integration-test database",
)
def test_concurrent_funding_cannot_overdraw_buyer_balance(client):
    buyer = register(
        client,
        full_name="Concurrent Buyer",
        email="concurrent-buyer@example.com",
        phone="+243000000012",
        role="BUYER",
    )
    first_seller = register(
        client,
        full_name="Concurrent Seller One",
        email="concurrent-seller1@example.com",
        phone="+243000000013",
        role="SELLER",
    )
    second_seller = register(
        client,
        full_name="Concurrent Seller Two",
        email="concurrent-seller2@example.com",
        phone="+243000000014",
        role="SELLER",
    )
    buyer_token = token_for(client, "concurrent-buyer@example.com")
    client.post(
        "/balances/demo-credit",
        json={"currency": "USD", "amount_minor": 1_000},
        headers=auth(buyer_token, "concurrent-credit-001"),
    )
    transaction_ids = []
    for seller, key in (
        (first_seller, "concurrent-create-001"),
        (second_seller, "concurrent-create-002"),
    ):
        response = client.post(
            "/transactions",
            json={
                "seller_id": seller["id"],
                "currency": "USD",
                "amount_minor": 800,
            },
            headers=auth(buyer_token, key),
        )
        assert response.status_code == 201
        transaction_ids.append(response.json()["id"])

    def fund(transaction_id: int, key: str) -> int:
        with TestClient(client.app) as concurrent_client:
            response = concurrent_client.post(
                f"/transactions/{transaction_id}/fund",
                headers=auth(buyer_token, key),
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda args: fund(*args),
                [
                    (transaction_ids[0], "concurrent-fund-001"),
                    (transaction_ids[1], "concurrent-fund-002"),
                ],
            )
        )

    assert sorted(results) == [200, 409]
    with client.app.state.test_session_factory() as db:
        balance = db.scalar(
            select(Balance).where(
                Balance.user_id == buyer["id"],
                Balance.currency == "USD",
            )
        )
    assert balance.available_minor == 200
    assert balance.locked_minor == 800
