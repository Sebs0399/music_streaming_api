from collections.abc import Callable
from typing import Any, TypeVar

from django.conf import settings

from streamers.validators import (
    SEARCH_LIMIT_DEFAULT,
    SEARCH_LIMIT_MAX,
    SEARCH_LIMIT_MIN,
    TWITCH_USERNAME_MAX_LENGTH,
    TWITCH_USERNAME_PATTERN,
)

_F = TypeVar("_F", bound=Callable[..., Any])


def api_summary(summary: str) -> Callable[[_F], _F]:
    """Attach an OpenAPI summary directly to a Django view function or method."""

    def decorator(view_func: _F) -> _F:
        setattr(view_func, "openapi_summary", summary)
        return view_func

    return decorator


def _get_summary(target: Any, method: str | None = None, default: str = "") -> str:
    func = getattr(target, method, target) if method else target
    return getattr(func, "openapi_summary", default)


def _api_response_schema(data_schema: dict[str, Any], example_message: str) -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["success", "message", "data"],
        "properties": {
            "success": {"type": "boolean", "example": True},
            "message": {"type": "string", "example": example_message},
            "data": data_schema,
        },
    }


def _error_response(description: str, *, include_errors: bool = False) -> dict[str, Any]:
    props: dict[str, Any] = {
        "success": {"type": "boolean", "example": False},
        "message": {"type": "string", "example": description},
        "data": {"nullable": True, "example": None},
    }
    if include_errors:
        props["errors"] = {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "example": "email"},
                    "message": {
                        "type": "string",
                        "example": "value is not a valid email address",
                    },
                },
            },
        }
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "properties": props,
                }
            }
        },
    }


def build_openapi_schema() -> dict[str, Any]:
    """Build the OpenAPI 3.0.3 specification for the Favorite Streamers API."""
    from streamers import views
    user_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "id": {"type": "string", "format": "uuid", "example": "0bdcd714-3c58-4c0b-a381-037f49fdb8f4"},
            "name": {"type": "string", "example": "Sebastián"},
            "email": {"type": "string", "format": "email", "example": "sebastian@example.com"},
            "age": {"type": "integer", "minimum": 0, "maximum": 150, "example": 27},
            "created_at": {"type": "string", "format": "date-time", "example": "2026-12-29T10:00:00Z"},
            "updated_at": {"type": "string", "format": "date-time", "example": "2026-12-29T10:00:00Z"},
        },
    }

    user_input_schema: dict[str, Any] = {
        "type": "object",
        "required": ["name", "email", "age"],
        "properties": {
            "name": {"type": "string", "minLength": 1, "maxLength": 100, "example": "Sebastián"},
            "email": {"type": "string", "format": "email", "maxLength": 254, "example": "sebastian@example.com"},
            "age": {"type": "integer", "minimum": 0, "maximum": 150, "example": 27},
        },
    }

    register_input_schema: dict[str, Any] = {
        "type": "object",
        "required": ["name", "email", "age", "password"],
        "properties": {
            "name": {"type": "string", "minLength": 1, "maxLength": 100, "example": "Sebastián"},
            "email": {"type": "string", "format": "email", "maxLength": 254, "example": "sebastian@example.com"},
            "age": {"type": "integer", "minimum": 0, "maximum": 150, "example": 27},
            "password": {"type": "string", "minLength": 8, "maxLength": 128, "example": "MiClaveSegura123"},
        },
    }

    login_input_schema: dict[str, Any] = {
        "type": "object",
        "required": ["email", "password"],
        "properties": {
            "email": {"type": "string", "format": "email", "example": "sebastian@example.com"},
            "password": {"type": "string", "example": "MiClaveSegura123"},
        },
    }

    auth_response_data_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "user": user_schema,
            "access_token": {"type": "string"},
            "token_type": {"type": "string", "example": "Bearer"},
            "expires_in": {"type": "integer", "example": 3600},
        },
    }

    bearer_security = [{"BearerAuth": []}]

    favorite_input_schema: dict[str, Any] = {
        "type": "object",
        "required": ["username"],
        "properties": {
            "username": {
                "type": "string",
                "minLength": 1,
                "maxLength": TWITCH_USERNAME_MAX_LENGTH,
                "pattern": TWITCH_USERNAME_PATTERN,
                "example": "rubius",
            },
        },
    }

    favorite_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "user_id": {"type": "string", "format": "uuid"},
            "twitch_id": {"type": "string", "example": "39276140"},
            "username": {"type": "string", "example": "rubius"},
            "display_name": {"type": "string", "example": "Rubius"},
            "profile_image_url": {"type": "string", "nullable": True},
            "added_at": {"type": "string", "format": "date-time", "example": "2026-12-29T10:05:00Z"},
        },
    }

    streamer_info_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "twitch_id": {"type": "string", "example": "39276140"},
            "username": {"type": "string", "example": "rubius"},
            "display_name": {"type": "string", "example": "Rubius"},
            "profile_image_url": {"type": "string", "nullable": True},
            "broadcaster_type": {"type": "string", "nullable": True, "example": "partner"},
            "description": {"type": "string", "nullable": True},
        },
    }

    live_status_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "twitch_id": {"type": "string", "example": "19571641"},
            "username": {"type": "string", "example": "ninja"},
            "display_name": {"type": "string", "example": "Ninja"},
            "is_live": {"type": "boolean", "example": True},
            "title": {"type": "string", "nullable": True},
            "game_name": {"type": "string", "nullable": True},
            "viewer_count": {"type": "integer", "nullable": True},
            "started_at": {"type": "string", "format": "date-time", "nullable": True},
        },
    }

    search_result_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "twitch_id": {"type": "string"},
            "username": {"type": "string"},
            "display_name": {"type": "string"},
            "profile_image_url": {"type": "string", "nullable": True},
            "is_live": {"type": "boolean"},
            "title": {"type": "string", "nullable": True},
            "game_name": {"type": "string", "nullable": True},
            "started_at": {"type": "string", "format": "date-time", "nullable": True},
        },
    }

    user_id_param = {
        "name": "user_id",
        "in": "path",
        "required": True,
        "schema": {"type": "string"},
        "description": "UUID del usuario",
    }
    twitch_id_param = {
        "name": "twitch_id",
        "in": "path",
        "required": True,
        "schema": {"type": "string"},
        "description": "ID numérico de Twitch del streamer",
    }
    username_param = {
        "name": "username",
        "in": "path",
        "required": True,
        "schema": {
            "type": "string",
            "minLength": 1,
            "maxLength": TWITCH_USERNAME_MAX_LENGTH,
            "pattern": TWITCH_USERNAME_PATTERN,
        },
        "description": "Login de Twitch del streamer (solo letras, números y guion bajo)",
    }

    return {
        "openapi": "3.0.3",
        "info": {
            "title": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "description": (
                "REST API construida con Django + SQLite para gestionar usuarios y sus "
                "streamers favoritos de Twitch (integración con Twitch Helix API)."
            ),
        },
        "components": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            }
        },
        "tags": [
            {"name": "Health", "description": "Estado del servicio"},
            {"name": "Auth", "description": "Registro, login y perfil autenticado (JWT)"},
            {"name": "Users", "description": "CRUD de usuarios (protegido con JWT)"},
            {"name": "Favorite Streamers", "description": "Gestión de streamers favoritos por usuario (protegido con JWT)"},
            {"name": "Twitch", "description": "Consultas en tiempo real a Twitch Helix API"},
        ],
        "paths": {
            "/health": {
                "get": {
                    "tags": ["Health"],
                    "summary": _get_summary(views.health_view, default="Health check"),
                    "responses": {
                        "200": {
                            "description": "API operativa",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"status": {"type": "string", "example": "ok"}},
                                    }
                                }
                            },
                        }
                    },
                }
            },
            "/api/auth/register": {
                "post": {
                    "tags": ["Auth"],
                    "summary": _get_summary(
                        views.AuthRegisterView, "post", "Registrar usuario y obtener JWT"
                    ),
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": register_input_schema}},
                    },
                    "responses": {
                        "201": {
                            "description": "Usuario registrado con token JWT",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        auth_response_data_schema,
                                        "User registered successfully",
                                    )
                                }
                            },
                        },
                        "400": _error_response("Request body must be valid JSON"),
                        "409": _error_response("A user with this email already exists"),
                        "422": _error_response("Validation error", include_errors=True),
                    },
                }
            },
            "/api/auth/login": {
                "post": {
                    "tags": ["Auth"],
                    "summary": _get_summary(views.AuthLoginView, "post", "Iniciar sesión y obtener JWT"),
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": login_input_schema}},
                    },
                    "responses": {
                        "200": {
                            "description": "Login exitoso con token JWT",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        auth_response_data_schema, "Login successful"
                                    )
                                }
                            },
                        },
                        "400": _error_response("Request body must be valid JSON"),
                        "401": _error_response("Invalid email or password"),
                        "422": _error_response("Validation error", include_errors=True),
                    },
                }
            },
            "/api/auth/me": {
                "get": {
                    "tags": ["Auth"],
                    "security": bearer_security,
                    "summary": _get_summary(views.AuthMeView, "get", "Obtener usuario autenticado"),
                    "responses": {
                        "200": {
                            "description": "Perfil del usuario autenticado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        user_schema,
                                        "Authenticated user retrieved successfully",
                                    )
                                }
                            },
                        },
                        "401": _error_response("Authentication required"),
                    },
                }
            },
            "/api/users": {
                "get": {
                    "tags": ["Users"],
                    "security": bearer_security,
                    "summary": _get_summary(views.UsersCollectionView, "get", "Listar usuarios"),
                    "responses": {
                        "200": {
                            "description": "Usuario autenticado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        {"type": "array", "items": user_schema},
                                        "Users retrieved successfully",
                                    )
                                }
                            },
                        },
                        "401": _error_response("Authentication required"),
                        "500": _error_response("Internal server error"),
                    },
                },
                "post": {
                    "tags": ["Users"],
                    "security": bearer_security,
                    "summary": _get_summary(views.UsersCollectionView, "post", "Crear usuario"),
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": user_input_schema}},
                    },
                    "responses": {
                        "201": {
                            "description": "Usuario creado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        user_schema, "User created successfully"
                                    )
                                }
                            },
                        },
                        "400": _error_response("Request body must be valid JSON"),
                        "401": _error_response("Authentication required"),
                        "409": _error_response("A user with this email already exists"),
                        "422": _error_response("Validation error", include_errors=True),
                    },
                },
            },
            "/api/users/{user_id}": {
                "parameters": [user_id_param],
                "get": {
                    "tags": ["Users"],
                    "security": bearer_security,
                    "summary": _get_summary(views.UserDetailView, "get", "Obtener usuario por ID"),
                    "responses": {
                        "200": {
                            "description": "Usuario encontrado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        user_schema, "User retrieved successfully"
                                    )
                                }
                            },
                        },
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User not found"),
                    },
                },
                "put": {
                    "tags": ["Users"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.UserDetailView,
                        "put",
                        "Actualizar usuario (reemplaza todos los campos)",
                    ),
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": user_input_schema}},
                    },
                    "responses": {
                        "200": {
                            "description": "Usuario actualizado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        user_schema, "User updated successfully"
                                    )
                                }
                            },
                        },
                        "400": _error_response("Request body must be valid JSON"),
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User not found"),
                        "409": _error_response("A user with this email already exists"),
                        "422": _error_response("Validation error", include_errors=True),
                    },
                },
                "delete": {
                    "tags": ["Users"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.UserDetailView,
                        "delete",
                        "Eliminar usuario y sus favoritos",
                    ),
                    "responses": {
                        "204": {"description": "Usuario eliminado"},
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User not found"),
                    },
                },
            },
            "/api/users/{user_id}/streamers": {
                "parameters": [user_id_param],
                "get": {
                    "tags": ["Favorite Streamers"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.FavoriteStreamersCollectionView,
                        "get",
                        "Listar streamers favoritos del usuario",
                    ),
                    "responses": {
                        "200": {
                            "description": "Lista de favoritos",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        {"type": "array", "items": favorite_schema},
                                        "Favorite streamers retrieved successfully",
                                    )
                                }
                            },
                        },
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User not found"),
                    },
                },
                "post": {
                    "tags": ["Favorite Streamers"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.FavoriteStreamersCollectionView,
                        "post",
                        "Agregar un streamer favorito desde Twitch",
                    ),
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": favorite_input_schema}},
                    },
                    "responses": {
                        "201": {
                            "description": "Favorito agregado",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        favorite_schema, "Favorite streamer added successfully"
                                    )
                                }
                            },
                        },
                        "400": _error_response("Request body must be valid JSON"),
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User or Twitch streamer not found"),
                        "409": _error_response("Streamer is already in the favorites"),
                        "422": _error_response("Validation error", include_errors=True),
                        "502": _error_response("Twitch authentication/API failure"),
                        "503": _error_response("Twitch is currently unavailable"),
                    },
                },
            },
            "/api/users/{user_id}/streamers/live": {
                "parameters": [user_id_param],
                "get": {
                    "tags": ["Favorite Streamers"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.FavoriteStreamersLiveView,
                        "get",
                        "Listar streamers favoritos que están en vivo",
                    ),
                    "responses": {
                        "200": {
                            "description": "Favoritos actualmente en vivo",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        {"type": "array", "items": live_status_schema},
                                        "Live favorite streamers retrieved successfully",
                                    )
                                }
                            },
                        },
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User not found"),
                        "502": _error_response("Twitch authentication/API failure"),
                        "503": _error_response("Twitch is currently unavailable"),
                    },
                },
            },
            "/api/users/{user_id}/streamers/{twitch_id}": {
                "parameters": [user_id_param, twitch_id_param],
                "delete": {
                    "tags": ["Favorite Streamers"],
                    "security": bearer_security,
                    "summary": _get_summary(
                        views.FavoriteStreamerDetailView,
                        "delete",
                        "Eliminar un streamer favorito",
                    ),
                    "responses": {
                        "204": {"description": "Favorito eliminado"},
                        "401": _error_response("Authentication required"),
                        "403": _error_response("Forbidden"),
                        "404": _error_response("User or favorite streamer not found"),
                    },
                },
            },
            "/api/twitch/search": {
                "get": {
                    "tags": ["Twitch"],
                    "summary": _get_summary(
                        views.TwitchSearchView,
                        "get",
                        "Buscar canales en Twitch",
                    ),
                    "parameters": [
                        {
                            "name": "username",
                            "in": "query",
                            "required": True,
                            "schema": {"type": "string", "minLength": 1, "maxLength": 100},
                            "description": "Nombre o término de búsqueda del canal",
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "required": False,
                            "schema": {
                                "type": "integer",
                                "minimum": SEARCH_LIMIT_MIN,
                                "maximum": SEARCH_LIMIT_MAX,
                                "default": SEARCH_LIMIT_DEFAULT,
                            },
                            "description": "Cantidad máxima de resultados a devolver (1 a 100)",
                        },
                    ],
                    "responses": {
                        "200": {
                            "description": "Resultados de búsqueda",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        {"type": "array", "items": search_result_schema},
                                        "Search completed successfully",
                                    )
                                }
                            },
                        },
                        "422": _error_response("Validation error", include_errors=True),
                        "502": _error_response("Twitch authentication/API failure"),
                        "503": _error_response("Twitch is currently unavailable"),
                    },
                }
            },
            "/api/twitch/streamers/{username}": {
                "parameters": [username_param],
                "get": {
                    "tags": ["Twitch"],
                    "summary": _get_summary(
                        views.TwitchStreamerView,
                        "get",
                        "Obtener información de un streamer de Twitch",
                    ),
                    "responses": {
                        "200": {
                            "description": "Información del streamer",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        streamer_info_schema,
                                        "Streamer retrieved successfully",
                                    )
                                }
                            },
                        },
                        "404": _error_response("Twitch streamer not found"),
                        "422": _error_response("Invalid Twitch username", include_errors=True),
                        "502": _error_response("Twitch authentication/API failure"),
                        "503": _error_response("Twitch is currently unavailable"),
                    },
                },
            },
            "/api/twitch/streamers/{username}/live": {
                "parameters": [username_param],
                "get": {
                    "tags": ["Twitch"],
                    "summary": _get_summary(
                        views.TwitchStreamerLiveView,
                        "get",
                        "Consultar si un streamer está en vivo",
                    ),
                    "responses": {
                        "200": {
                            "description": "Estado en vivo del streamer",
                            "content": {
                                "application/json": {
                                    "schema": _api_response_schema(
                                        live_status_schema,
                                        "Live status retrieved successfully",
                                    )
                                }
                            },
                        },
                        "404": _error_response("Twitch streamer not found"),
                        "422": _error_response("Invalid Twitch username", include_errors=True),
                        "502": _error_response("Twitch authentication/API failure"),
                        "503": _error_response("Twitch is currently unavailable"),
                    },
                },
            },
        },
    }


def render_swagger_html() -> str:
    """Return a standalone Swagger UI HTML page pointing to /openapi.json."""
    title = f"{settings.APP_NAME} - Swagger UI"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css" />
  <style>
    html {{ box-sizing: border-box; overflow-y: scroll; }}
    *, *:before, *:after {{ box-sizing: inherit; }}
    body {{ margin: 0; background: #fafafa; }}
  </style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-standalone-preset.js"></script>
  <script>
    window.onload = () => {{
      window.ui = SwaggerUIBundle({{
        url: "/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        presets: [
          SwaggerUIBundle.presets.apis,
          SwaggerUIStandalonePreset
        ],
        layout: "BaseLayout"
      }});
    }};
  </script>
</body>
</html>
"""

