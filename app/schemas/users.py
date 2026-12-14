from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    full_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=5, max_length=30)
    email: EmailStr
    role: Literal["BUYER", "SELLER"]
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("full_name", "phone", mode="before")
    @classmethod
    def strip_whitespace(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    role: str
    phone: str
    email: EmailStr
    is_active: bool


class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
