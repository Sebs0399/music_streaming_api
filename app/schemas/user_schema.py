from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


class ApiResponse(BaseModel):
    success: bool = True
    message: str
    data: Any = None


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    age: int = Field(ge=0, le=150)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class UserUpdate(UserCreate):
    """PUT replaces all user fields, so it shares the creation rules."""
