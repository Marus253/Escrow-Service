from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.config import settings
from app.core.database import DbSession
from app.core.dependencies import CurrentUser
from app.core.idempotency import (
    IdempotencyKey,
    commit_idempotent,
    replay_if_recorded,
    request_fingerprint,
)
from app.models.transaction import AuditLog
from app.models.users import Balance
from app.schemas.transactions import BalanceRead, DemoCreditCreate

router = APIRouter(prefix="/balances", tags=["Balances"])


@router.get("", response_model=list[BalanceRead])
def list_balances(user: CurrentUser, db: DbSession) -> list[Balance]:
    return list(
        db.scalars(
            select(Balance)
            .where(Balance.user_id == user.id)
            .order_by(Balance.currency)
        ).all()
    )


@router.post("/demo-credit", response_model=BalanceRead)
def add_demo_credit(
    payload: DemoCreditCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Balance:
    if settings.environment == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Les crédits fictifs sont désactivés en production",
        )

    fingerprint = request_fingerprint(
        "DEMO_CREDIT",
        {"currency": payload.currency, "amount_minor": payload.amount_minor},
    )
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay

    balance = db.scalar(
        select(Balance)
        .where(
            Balance.user_id == user.id,
            Balance.currency == payload.currency,
        )
        .with_for_update()
    )
    if balance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Solde introuvable pour cette devise",
        )

    balance.available_minor += payload.amount_minor
    db.add(
        AuditLog(
            action="DEMO_CREDIT",
            details={
                "amount_minor": payload.amount_minor,
                "currency": payload.currency,
                "simulated": True,
            },
            balance_id=balance.id,
            user_id=user.id,
        )
    )
    db.flush()
    response_body = BalanceRead.model_validate(balance).model_dump(mode="json")
    replay = commit_idempotent(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        response_status=status.HTTP_200_OK,
        response_body=response_body,
    )
    if replay is not None:
        return replay
    db.refresh(balance)
    return balance
