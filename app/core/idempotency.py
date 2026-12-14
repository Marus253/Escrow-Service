import hashlib
import json
from typing import Annotated

from fastapi import Header, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import DbSession
from app.models.transaction import IdempotencyRecord

IdempotencyKey = Annotated[
    str,
    Header(alias="Idempotency-Key", min_length=1, max_length=255),
]


def request_fingerprint(action: str, payload: dict[str, object]) -> str:
    canonical_request = json.dumps(
        {"action": action, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()


def _existing_record(
    db: DbSession,
    user_id: int,
    key: str,
) -> IdempotencyRecord | None:
    return db.scalar(
        select(IdempotencyRecord)
        .where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.idempotency_key == key,
        )
        .with_for_update()
    )


def _replay(
    record: IdempotencyRecord,
    request_hash: str,
) -> JSONResponse:
    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette Idempotency-Key a déjà été utilisée avec une autre requête",
        )
    return JSONResponse(
        status_code=record.response_status,
        content=record.response_body,
    )


def replay_if_recorded(
    db: DbSession,
    *,
    user_id: int,
    key: str,
    request_hash: str,
) -> JSONResponse | None:
    normalized_key = key.strip()
    if not normalized_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key ne peut pas être vide",
        )
    record = _existing_record(db, user_id, normalized_key)
    if record is None:
        return None
    return _replay(record, request_hash)


def commit_idempotent(
    db: DbSession,
    *,
    user_id: int,
    key: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, object],
) -> JSONResponse | None:
    normalized_key = key.strip()
    record = IdempotencyRecord(
        user_id=user_id,
        idempotency_key=normalized_key,
        request_hash=request_hash,
        response_status=response_status,
        response_body=response_body,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _existing_record(db, user_id, normalized_key)
        if existing is None:
            raise
        return _replay(existing, request_hash)
    return None
