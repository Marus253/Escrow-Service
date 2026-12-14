from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.database import DbSession
from app.routers import auth, balances, transactions, users


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.jwt_secret_key:
        raise RuntimeError("JWT_SECRET_KEY must be configured before starting the API")
    if settings.environment == "production" and settings.database_url.startswith("sqlite"):
        raise RuntimeError("Production requires PostgreSQL; SQLite is for local development only")
    yield


app = FastAPI(
    title=settings.app_name,
    description="API de démonstration pour un service de séquestre à fonds fictifs.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(balances.router)
app.include_router(transactions.router)


@app.get("/health", tags=["Health"])
def health_check(db: DbSession) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="La base de données est indisponible",
        ) from error
    return {"status": "ok", "database": "ok"}
