from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, transaction

from streamers.auth import create_access_token
from streamers.exceptions import ConflictError, UnauthorizedError
from streamers.models import User, utc_now
from streamers.validators import LoginInput, RegisterInput


class AuthService:
    def register(self, data: RegisterInput) -> dict:
        with transaction.atomic():
            if User.objects.filter(email__iexact=data.email).exists():
                raise ConflictError("A user with this email already exists")
            now = utc_now()
            try:
                user = User.objects.create(
                    name=data.name,
                    email=data.email,
                    age=data.age,
                    password=make_password(data.password),
                    created_at=now,
                    updated_at=now,
                )
            except IntegrityError as exc:
                raise ConflictError("A user with this email already exists") from exc

        token, expires_in = create_access_token(user)
        return {
            "user": user.to_dict(),
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": expires_in,
        }

    def login(self, data: LoginInput) -> dict:
        user = User.objects.filter(email__iexact=data.email).first()
        if user is None or not user.password or not check_password(data.password, user.password):
            raise UnauthorizedError("Invalid email or password")

        token, expires_in = create_access_token(user)
        return {
            "user": user.to_dict(),
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": expires_in,
        }

