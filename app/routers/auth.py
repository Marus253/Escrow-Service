from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import DbSession
from app.core.security import create_access_token, hash_password, verify_password
from app.models.users import Balance, User
from app.schemas.users import TokenRead, UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register(payload: UserCreate, db: DbSession) -> User:
    user = User(
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
        email=str(payload.email).lower(),
        password_hash=hash_password(payload.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.flush()
        db.add_all(
            [
                Balance(user_id=user.id, currency="USD"),
                Balance(user_id=user.id, currency="CDF"),
            ]
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate_user = db.scalar(
            select(User.id).where(
                (User.email == user.email) | (User.phone == user.phone)
            )
        )
        if duplicate_user is None:
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un compte existe déjà avec cet e-mail ou ce numéro de téléphone",
        ) from None
    db.refresh(user)
    return user


@router.post("/token", response_model=TokenRead)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> TokenRead:
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(
        form.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou mot de passe invalide",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        token = create_access_token(str(user.id))
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le service d'authentification n'est pas configuré",
        ) from error
    return TokenRead(access_token=token)
