from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.database import DbSession
from app.core.dependencies import CurrentUser
from app.core.idempotency import (
    IdempotencyKey,
    commit_idempotent,
    replay_if_recorded,
    request_fingerprint,
)
from app.models.transaction import AuditLog, Transaction
from app.models.users import Balance, User
from app.schemas.transactions import (
    AuditLogRead,
    DeliveryCreate,
    DisputeCreate,
    DisputeResolution,
    TransactionCreate,
    TransactionRead,
)

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _transaction_or_404(
    db: DbSession,
    transaction_id: int,
    *,
    lock: bool = False,
) -> Transaction:
    query = select(Transaction).where(Transaction.id == transaction_id)
    if lock:
        query = query.with_for_update()
    transaction = db.scalar(query)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Transaction introuvable")
    return transaction


def _balance_or_409(db: DbSession, user_id: int, currency: str) -> Balance:
    balance = db.scalar(
        select(Balance)
        .where(Balance.user_id == user_id, Balance.currency == currency)
        .with_for_update()
    )
    if balance is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solde introuvable; contactez le support",
        )
    return balance


def _write_audit(
    db: DbSession,
    *,
    action: str,
    actor_id: int,
    transaction: Transaction,
    details: dict[str, object],
    balance_id: int | None = None,
) -> None:
    db.add(
        AuditLog(
            action=action,
            details=details,
            user_id=actor_id,
            transaction_id=transaction.id,
            balance_id=balance_id,
        )
    )


def _ensure_participant(user: User, transaction: Transaction) -> None:
    if user.role == "ADMIN":
        return
    if (
        transaction.buyer_id == user.id
        and user.role == "BUYER"
        or transaction.seller_id == user.id
        and user.role == "SELLER"
    ):
        return
    raise HTTPException(status_code=403, detail="Accès refusé à cette transaction")


def _require_status(transaction: Transaction, expected: str | tuple[str, ...]) -> None:
    expected_statuses = (expected,) if isinstance(expected, str) else expected
    if transaction.status not in expected_statuses:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transition impossible : statut actuel {transaction.status}",
        )


def _transaction_snapshot(transaction: Transaction) -> dict[str, object]:
    return TransactionRead.model_validate(transaction).model_dump(mode="json")


def _commit_transaction_response(
    db: DbSession,
    *,
    user_id: int,
    key: str,
    request_hash: str,
    transaction: Transaction,
    response_status: int = status.HTTP_200_OK,
) -> JSONResponse | None:
    db.flush()
    return commit_idempotent(
        db,
        user_id=user_id,
        key=key,
        request_hash=request_hash,
        response_status=response_status,
        response_body=_transaction_snapshot(transaction),
    )


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    if user.role != "BUYER":
        raise HTTPException(status_code=403, detail="Seul un acheteur peut créer un séquestre")
    if user.id == payload.seller_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="L'acheteur et le vendeur doivent être différents",
        )

    fingerprint = request_fingerprint(
        "CREATE_TRANSACTION",
        {
            "seller_id": payload.seller_id,
            "currency": payload.currency,
            "amount_minor": payload.amount_minor,
        },
    )
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay

    seller = db.scalar(
        select(User).where(
            User.id == payload.seller_id,
            User.role == "SELLER",
            User.is_active.is_(True),
        )
    )
    if seller is None:
        raise HTTPException(status_code=404, detail="Vendeur introuvable")

    transaction = Transaction(
        buyer_id=user.id,
        seller_id=seller.id,
        currency=payload.currency,
        amount_minor=payload.amount_minor,
    )
    db.add(transaction)
    db.flush()
    _write_audit(
        db,
        action="TRANSACTION_CREATED",
        actor_id=user.id,
        transaction=transaction,
        details={
            "amount_minor": payload.amount_minor,
            "currency": payload.currency,
        },
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
        response_status=status.HTTP_201_CREATED,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


@router.get("", response_model=list[TransactionRead])
def list_transactions(
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[Transaction]:
    if user.role == "ADMIN":
        query = select(Transaction)
    elif user.role == "BUYER":
        query = select(Transaction).where(Transaction.buyer_id == user.id)
    else:
        query = select(Transaction).where(Transaction.seller_id == user.id)
    return list(
        db.scalars(
            query.order_by(Transaction.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


@router.get("/{transaction_id}", response_model=TransactionRead)
def read_transaction(
    transaction_id: int,
    user: CurrentUser,
    db: DbSession,
) -> Transaction:
    transaction = _transaction_or_404(db, transaction_id)
    _ensure_participant(user, transaction)
    return transaction


@router.get("/{transaction_id}/logs", response_model=list[AuditLogRead])
def list_transaction_logs(
    transaction_id: int,
    user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[AuditLog]:
    transaction = _transaction_or_404(db, transaction_id)
    _ensure_participant(user, transaction)
    return list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.transaction_id == transaction.id)
            .order_by(AuditLog.created_at, AuditLog.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


@router.post("/{transaction_id}/fund", response_model=TransactionRead)
def fund_transaction(
    transaction_id: int,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    if user.id != transaction.buyer_id or user.role != "BUYER":
        raise HTTPException(status_code=403, detail="Seul l'acheteur peut financer")

    fingerprint = request_fingerprint("FUND", {"transaction_id": transaction_id})
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, "CREATED")

    balance = _balance_or_409(db, user.id, transaction.currency)
    if balance.available_minor < transaction.amount_minor:
        raise HTTPException(status_code=409, detail="Solde disponible insuffisant")

    balance.available_minor -= transaction.amount_minor
    balance.locked_minor += transaction.amount_minor
    transaction.status = "FUNDED"
    _write_audit(
        db,
        action="TRANSACTION_FUNDED",
        actor_id=user.id,
        transaction=transaction,
        details={
            "amount_minor": transaction.amount_minor,
            "currency": transaction.currency,
        },
        balance_id=balance.id,
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/deliver", response_model=TransactionRead)
def deliver_transaction(
    transaction_id: int,
    payload: DeliveryCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    if user.id != transaction.seller_id or user.role != "SELLER":
        raise HTTPException(status_code=403, detail="Seul le vendeur peut déclarer la livraison")

    fingerprint = request_fingerprint(
        "DELIVER",
        {
            "transaction_id": transaction_id,
            "reference": payload.reference,
            "proof": payload.proof,
        },
    )
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, "FUNDED")

    transaction.delivery_reference = payload.reference
    transaction.delivery_proof = payload.proof
    transaction.status = "DELIVERED"
    _write_audit(
        db,
        action="TRANSACTION_DELIVERED",
        actor_id=user.id,
        transaction=transaction,
        details={"reference": payload.reference},
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


def _transfer_locked_funds(
    db: DbSession,
    transaction: Transaction,
    *,
    refund: bool,
) -> int:
    buyer_balance = _balance_or_409(db, transaction.buyer_id, transaction.currency)
    if buyer_balance.locked_minor < transaction.amount_minor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Fonds bloqués insuffisants; contactez le support",
        )

    buyer_balance.locked_minor -= transaction.amount_minor
    if refund:
        buyer_balance.available_minor += transaction.amount_minor
        return buyer_balance.id

    seller_balance = _balance_or_409(db, transaction.seller_id, transaction.currency)
    seller_balance.available_minor += transaction.amount_minor
    return seller_balance.id


@router.post("/{transaction_id}/release", response_model=TransactionRead)
def release_transaction(
    transaction_id: int,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    if user.id != transaction.buyer_id or user.role != "BUYER":
        raise HTTPException(status_code=403, detail="Seul l'acheteur peut libérer les fonds")

    fingerprint = request_fingerprint("RELEASE", {"transaction_id": transaction_id})
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, "DELIVERED")

    balance_id = _transfer_locked_funds(db, transaction, refund=False)
    transaction.status = "RELEASED"
    _write_audit(
        db,
        action="TRANSACTION_RELEASED",
        actor_id=user.id,
        transaction=transaction,
        details={
            "amount_minor": transaction.amount_minor,
            "currency": transaction.currency,
        },
        balance_id=balance_id,
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/dispute", response_model=TransactionRead)
def dispute_transaction(
    transaction_id: int,
    payload: DisputeCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    _ensure_participant(user, transaction)
    if user.role not in {"BUYER", "SELLER"}:
        raise HTTPException(status_code=403, detail="Seul l'acheteur ou le vendeur peut ouvrir un litige")

    fingerprint = request_fingerprint(
        "DISPUTE",
        {"transaction_id": transaction_id, "reason": payload.reason},
    )
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, ("FUNDED", "DELIVERED"))

    admin = db.scalar(
        select(User)
        .where(
            User.role == "ADMIN",
            User.is_active.is_(True),
            User.id.not_in((transaction.buyer_id, transaction.seller_id)),
        )
        .order_by(User.id)
        .limit(1)
    )
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Aucun administrateur actif n'est disponible pour arbitrer",
        )

    transaction.status = "DISPUTED"
    transaction.mediator_id = admin.id
    transaction.dispute_reason = payload.reason
    _write_audit(
        db,
        action="TRANSACTION_DISPUTED",
        actor_id=user.id,
        transaction=transaction,
        details={"reason": payload.reason, "admin_id": admin.id},
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/resolve", response_model=TransactionRead)
def resolve_dispute(
    transaction_id: int,
    payload: DisputeResolution,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    if user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Seul un administrateur peut trancher")

    fingerprint = request_fingerprint(
        "RESOLVE",
        {
            "transaction_id": transaction_id,
            "decision": payload.decision,
            "reason": payload.reason,
        },
    )
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, "DISPUTED")

    refund = payload.decision == "REFUND"
    balance_id = _transfer_locked_funds(db, transaction, refund=refund)
    transaction.status = "REFUNDED" if refund else "RELEASED"
    transaction.resolution_reason = payload.reason
    _write_audit(
        db,
        action=f"DISPUTE_{payload.decision}",
        actor_id=user.id,
        transaction=transaction,
        details={"decision": payload.decision, "reason": payload.reason},
        balance_id=balance_id,
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/cancel", response_model=TransactionRead)
def cancel_transaction(
    transaction_id: int,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: IdempotencyKey,
) -> Transaction | JSONResponse:
    transaction = _transaction_or_404(db, transaction_id, lock=True)
    if user.id != transaction.buyer_id or user.role != "BUYER":
        raise HTTPException(status_code=403, detail="Seul l'acheteur peut annuler")

    fingerprint = request_fingerprint("CANCEL", {"transaction_id": transaction_id})
    replay = replay_if_recorded(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
    )
    if replay is not None:
        return replay
    _require_status(transaction, "CREATED")

    transaction.status = "CANCELLED"
    _write_audit(
        db,
        action="TRANSACTION_CANCELLED",
        actor_id=user.id,
        transaction=transaction,
        details={"funds_moved": False},
    )
    replay = _commit_transaction_response(
        db,
        user_id=user.id,
        key=idempotency_key,
        request_hash=fingerprint,
        transaction=transaction,
    )
    if replay is not None:
        return replay
    db.refresh(transaction)
    return transaction
