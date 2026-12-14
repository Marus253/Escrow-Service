from fastapi import APIRouter

from app.core.dependencies import CurrentUser
from app.schemas.users import UserRead

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserRead)
def read_user(user: CurrentUser) -> UserRead:
    return user
