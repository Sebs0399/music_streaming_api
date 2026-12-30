from django.db import IntegrityError, transaction

from streamers.exceptions import ConflictError, NotFoundError
from streamers.models import User, utc_now
from streamers.validators import UserInput


class UserService:
    def create(self, data: UserInput) -> dict:
        with transaction.atomic():
            if User.objects.filter(email__iexact=data.email).exists():
                raise ConflictError("A user with this email already exists")
            now = utc_now()
            try:
                user = User.objects.create(
                    name=data.name,
                    email=data.email,
                    age=data.age,
                    created_at=now,
                    updated_at=now,
                )
            except IntegrityError as exc:
                raise ConflictError("A user with this email already exists") from exc
            return user.to_dict()

    def list(self) -> list[dict]:
        return [user.to_dict() for user in User.objects.all()]

    def get_model(self, user_id: str) -> User:
        user = User.objects.filter(id=user_id).first()
        if user is None:
            raise NotFoundError("User not found")
        return user

    def get(self, user_id: str) -> dict:
        return self.get_model(user_id).to_dict()

    def update(self, user_id: str, data: UserInput) -> dict:
        with transaction.atomic():
            user = self.get_model(user_id)
            if User.objects.filter(email__iexact=data.email).exclude(id=user_id).exists():
                raise ConflictError("A user with this email already exists")
            user.name = data.name
            user.email = data.email
            user.age = data.age
            user.updated_at = utc_now()
            try:
                user.save(update_fields=["name", "email", "age", "updated_at"])
            except IntegrityError as exc:
                raise ConflictError("A user with this email already exists") from exc
            return user.to_dict()

    def delete(self, user_id: str) -> None:
        with transaction.atomic():
            user = self.get_model(user_id)
            # ForeignKey on_delete=models.CASCADE removes favorite streamers automatically.
            user.delete()

