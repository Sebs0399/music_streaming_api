import uuid

from app.core.exceptions import ConflictError, NotFoundError
from app.core.utils import utc_now
from app.models.user import User
from app.schemas.user_schema import UserCreate, UserUpdate
from app.storage.json_repository import JsonRepository


class UserService:
    def __init__(self, users: JsonRepository, favorites: JsonRepository) -> None:
        self._users = users
        self._favorites = favorites

    def _email_taken(self, email: str, exclude_id: str | None = None) -> bool:
        email = email.lower()
        return any(
            r["email"].lower() == email and r["id"] != exclude_id
            for r in self._users.read_all()
        )

    def create(self, data: UserCreate) -> dict:
        with self._users.lock:
            if self._email_taken(data.email):
                raise ConflictError("A user with this email already exists")
            now = utc_now()
            user = User(
                id=str(uuid.uuid4()),
                name=data.name,
                email=data.email,
                age=data.age,
                created_at=now,
                updated_at=now,
            )
            return self._users.insert(user.model_dump(mode="json"))

    def list(self) -> list[dict]:
        return self._users.read_all()

    def get(self, user_id: str) -> dict:
        user = self._users.find_one(lambda r: r["id"] == user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    def update(self, user_id: str, data: UserUpdate) -> dict:
        with self._users.lock:
            self.get(user_id)
            if self._email_taken(data.email, exclude_id=user_id):
                raise ConflictError("A user with this email already exists")
            changes = {
                "name": data.name,
                "email": data.email,
                "age": data.age,
                "updated_at": utc_now().isoformat().replace("+00:00", "Z"),
            }
            updated = self._users.update(lambda r: r["id"] == user_id, changes)
            return updated  # type: ignore[return-value]

    def delete(self, user_id: str) -> None:
        with self._users.lock:
            self.get(user_id)
            self._users.delete(lambda r: r["id"] == user_id)
            self._favorites.delete(lambda r: r["user_id"] == user_id)
