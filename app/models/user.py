from datetime import datetime

from pydantic import BaseModel


class User(BaseModel):
    id: str
    name: str
    email: str
    age: int
    created_at: datetime
    updated_at: datetime
