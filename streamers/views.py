from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from streamers.auth import require_auth, require_self
from streamers.middleware import json_response
from streamers.openapi import api_summary, build_openapi_schema, render_swagger_html
from streamers.services.auth_service import AuthService
from streamers.services.favorite_streamer_service import FavoriteStreamerService
from streamers.services.twitch_service import get_twitch_service
from streamers.services.user_service import UserService
from streamers.validators import (
    parse_json_body,
    validate_favorite_streamer_payload,
    validate_login_payload,
    validate_register_payload,
    validate_search_params,
    validate_twitch_username,
    validate_user_payload,
)

auth_service = AuthService()
user_service = UserService()


def _favorite_service() -> FavoriteStreamerService:
    return FavoriteStreamerService(user_service, get_twitch_service())


@require_GET
def swagger_ui_view(request: HttpRequest) -> HttpResponse:
    return HttpResponse(render_swagger_html(), content_type="text/html; charset=utf-8")


@require_GET
def openapi_schema_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse(
        build_openapi_schema(),
        json_dumps_params={"ensure_ascii": False},
    )


@require_GET
@api_summary("Verificar estado de la API")
def health_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


@method_decorator(csrf_exempt, name="dispatch")
class AuthRegisterView(View):
    http_method_names = ["post"]

    @api_summary("Registrar un nuevo usuario y obtener JWT")
    def post(self, request: HttpRequest) -> JsonResponse:
        payload = parse_json_body(request)
        validated = validate_register_payload(payload)
        result = auth_service.register(validated)
        return json_response(
            data=result,
            message="User registered successfully",
            status=201,
        )


@method_decorator(csrf_exempt, name="dispatch")
class AuthLoginView(View):
    http_method_names = ["post"]

    @api_summary("Iniciar sesión y obtener JWT")
    def post(self, request: HttpRequest) -> JsonResponse:
        payload = parse_json_body(request)
        validated = validate_login_payload(payload)
        result = auth_service.login(validated)
        return json_response(
            data=result,
            message="Login successful",
        )


@method_decorator(csrf_exempt, name="dispatch")
class AuthMeView(View):
    http_method_names = ["get"]

    @require_auth
    @api_summary("Obtener el usuario autenticado")
    def get(self, request: HttpRequest) -> JsonResponse:
        return json_response(
            data=request.auth_user.to_dict(),  # type: ignore[attr-defined]
            message="Authenticated user retrieved successfully",
        )


@method_decorator(csrf_exempt, name="dispatch")
class UsersCollectionView(View):
    http_method_names = ["get", "post"]

    @require_auth
    @api_summary("Listar el usuario autenticado")
    def get(self, request: HttpRequest) -> JsonResponse:
        return json_response(
            data=[request.auth_user.to_dict()],  # type: ignore[attr-defined]
            message="Users retrieved successfully",
        )

    @require_auth
    @api_summary("Crear un nuevo usuario (requiere autenticación)")
    def post(self, request: HttpRequest) -> JsonResponse:
        payload = parse_json_body(request)
        validated = validate_user_payload(payload)
        created = user_service.create(validated)
        return json_response(
            data=created,
            message="User created successfully",
            status=201,
        )


@method_decorator(csrf_exempt, name="dispatch")
class UserDetailView(View):
    http_method_names = ["get", "put", "delete"]

    @require_self
    @api_summary("Obtener usuario por ID")
    def get(self, request: HttpRequest, user_id: str) -> JsonResponse:
        return json_response(
            data=user_service.get(user_id),
            message="User retrieved successfully",
        )

    @require_self
    @api_summary("Actualizar un usuario")
    def put(self, request: HttpRequest, user_id: str) -> JsonResponse:
        payload = parse_json_body(request)
        validated = validate_user_payload(payload)
        updated = user_service.update(user_id, validated)
        return json_response(
            data=updated,
            message="User updated successfully",
        )

    @require_self
    @api_summary("Eliminar usuario y sus favoritos")
    def delete(self, request: HttpRequest, user_id: str) -> HttpResponse:
        user_service.delete(user_id)
        return HttpResponse(status=204)


@method_decorator(csrf_exempt, name="dispatch")
class FavoriteStreamersCollectionView(View):
    http_method_names = ["get", "post"]

    @require_self
    @api_summary("Listar streamers favoritos de un usuario")
    def get(self, request: HttpRequest, user_id: str) -> JsonResponse:
        return json_response(
            data=_favorite_service().list(user_id),
            message="Favorite streamers retrieved successfully",
        )

    @require_self
    @api_summary("Agregar un streamer favorito desde Twitch")
    def post(self, request: HttpRequest, user_id: str) -> JsonResponse:
        payload = parse_json_body(request)
        validated = validate_favorite_streamer_payload(payload)
        added = _favorite_service().add(user_id, validated.username)
        return json_response(
            data=added,
            message="Favorite streamer added successfully",
            status=201,
        )


@method_decorator(csrf_exempt, name="dispatch")
class FavoriteStreamersLiveView(View):
    http_method_names = ["get"]

    @require_self
    @api_summary("Listar streamers favoritos en vivo")
    def get(self, request: HttpRequest, user_id: str) -> JsonResponse:
        return json_response(
            data=_favorite_service().list_live(user_id),
            message="Live favorite streamers retrieved successfully",
        )


@method_decorator(csrf_exempt, name="dispatch")
class FavoriteStreamerDetailView(View):
    http_method_names = ["delete"]

    @require_self
    @api_summary("Eliminar un streamer favorito")
    def delete(self, request: HttpRequest, user_id: str, twitch_id: str) -> HttpResponse:
        _favorite_service().remove(user_id, twitch_id)
        return HttpResponse(status=204)


@method_decorator(csrf_exempt, name="dispatch")
class TwitchSearchView(View):
    http_method_names = ["get"]

    @api_summary("Buscar canales en Twitch")
    def get(self, request: HttpRequest) -> JsonResponse:
        query, limit = validate_search_params(request)
        results = get_twitch_service().search_streamers(query, limit=limit)
        return json_response(
            data=[r.to_dict() for r in results],
            message="Search completed successfully",
        )


@method_decorator(csrf_exempt, name="dispatch")
class TwitchStreamerView(View):
    http_method_names = ["get"]

    @api_summary("Obtener información de un streamer de Twitch")
    def get(self, request: HttpRequest, username: str) -> JsonResponse:
        clean_username = validate_twitch_username(username)
        streamer = get_twitch_service().get_streamer(clean_username)
        return json_response(
            data=streamer.to_dict(),
            message="Streamer retrieved successfully",
        )


@method_decorator(csrf_exempt, name="dispatch")
class TwitchStreamerLiveView(View):
    http_method_names = ["get"]

    @api_summary("Consultar si un streamer está en vivo")
    def get(self, request: HttpRequest, username: str) -> JsonResponse:
        clean_username = validate_twitch_username(username)
        live_status = get_twitch_service().get_live_status(clean_username)
        return json_response(
            data=live_status.to_dict(),
            message="Live status retrieved successfully",
        )

