# Favorite Streamers API by Sebas

REST API built with **Django** and **SQLite** to manage users and their favorite Twitch streamers (via the Twitch Helix API). Client-server communication uses **JSON** exclusively, with explicit data validation and unified JSON error handling.

## Architecture

```
.
├── manage.py
├── config/                    # Django project settings, root URLs, WSGI/ASGI
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── streamers/                 # Main Django app
│   ├── models.py              # SQLite ORM models (User, FavoriteStreamer)
│   ├── admin.py               # Django Admin registration
│   ├── exceptions.py          # Domain exceptions (400, 404, 409, 422, 500, 502, 503)
│   ├── middleware.py          # Global JSON error handling middleware & response helpers
│   ├── validators.py          # JSON body & query parameter validation
│   ├── views.py               # HTTP JSON API views
│   ├── urls.py                # Endpoint routes
│   ├── tests/                 # Test suite (models, validators, API, Twitch mocked)
│   ├── migrations/            # Database schema migrations
│   └── services/              # Business logic (user, twitch, favorite streamer)
├── db.sqlite3                 # SQLite database (auto-created by migrate)
├── requirements.txt
└── .env.example
```

Layers: views → validators / services → Django ORM (SQLite) / Twitch Helix client.

## Requirements

- Python 3.12+ (tested on Python 3.14)
- A Twitch developer application (only for the Twitch features)

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env        # Linux/macOS: cp .env.example .env
python manage.py migrate
```

## Configuration

| Variable | Description |
|---|---|
| `APP_NAME`, `APP_VERSION`, `APP_ENV` | Application metadata |
| `DEBUG` | `true` enables debug mode and debug logging |
| `DJANGO_SECRET_KEY` | Django secret key (use a strong value in production) |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts (default: `localhost,127.0.0.1,testserver`) |
| `SQLITE_DB_PATH` | Optional; overrides the SQLite database file path (default: `./db.sqlite3`) |
| `TWITCH_CLIENT_ID` | Twitch application client ID |
| `TWITCH_CLIENT_SECRET` | Twitch application client secret |

`.env` and `db.sqlite3` are git-ignored. Never commit credentials or database files.

### Getting Twitch credentials

1. Go to <https://dev.twitch.tv/console> and log in (enable 2FA if requested).
2. **Register Your Application**: any name, OAuth Redirect URL `http://localhost`, category *Application Integration*.
3. Open the app's **Manage** page, copy the **Client ID** and generate a **New Secret**.
4. Put both in `.env`.

The API uses the OAuth *Client Credentials* flow; the app token is cached in memory (thread-safe) until shortly before it expires and refreshed automatically (also once on a 401 from Twitch).

## Running

```bash
python manage.py runserver
```

Default URL: <http://127.0.0.1:8000>

- Swagger UI: <http://127.0.0.1:8000/> (también en <http://127.0.0.1:8000/docs>)
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>
- Health check: <http://127.0.0.1:8000/health>
- Django Admin: <http://127.0.0.1:8000/admin/>

## Running Tests

```bash
python manage.py test
```

## Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/users` | Create user (201) |
| GET | `/api/users` | List users |
| GET | `/api/users/{user_id}` | Get user |
| PUT | `/api/users/{user_id}` | Update user (all fields) |
| DELETE | `/api/users/{user_id}` | Delete user + favorites (204) |
| GET | `/api/twitch/streamers/{username}` | Streamer info |
| GET | `/api/twitch/streamers/{username}/live` | Live status |
| GET | `/api/twitch/search?username=name` | Search channels |
| POST | `/api/users/{user_id}/streamers` | Add favorite (body: `{"username": "..."}`) |
| GET | `/api/users/{user_id}/streamers` | List favorites |
| GET | `/api/users/{user_id}/streamers/live` | Favorites currently live |
| DELETE | `/api/users/{user_id}/streamers/{twitch_id}` | Remove favorite (204) |

Status codes: 200, 201, 204, 400 (invalid JSON), 404 (not found), 405 (method not allowed), 409 (duplicate), 422 (validation), 500 (internal/database), 502 (Twitch auth/API failure), 503 (Twitch unavailable or not configured).

### Response format

All API responses use `{"success", "message", "data"}`; errors have `success: false`, `data: null` (422 adds an `errors` list). Internal details, paths, stack traces, and secrets are never returned.

### Examples

`POST /api/users`
```json
{ "name": "Sebastian", "email": "sebastian@example.com", "age": 27 }
```
```json
{
  "success": true,
  "message": "User created successfully",
  "data": {
    "id": "6f1c0c3e-7a5e-4a43-9b52-0d2f3c1b8a11",
    "name": "Sebastian",
    "email": "sebastian@example.com",
    "age": 27,
    "created_at": "2026-11-22T10:00:00Z",
    "updated_at": "2026-11-22T10:00:00Z"
  }
}
```

`GET /api/twitch/streamers/ninja/live`
```json
{
  "success": true,
  "message": "Live status retrieved successfully",
  "data": {
    "twitch_id": "19571641",
    "username": "ninja",
    "display_name": "Ninja",
    "is_live": true,
    "title": "Playing now",
    "game_name": "Fortnite",
    "viewer_count": 1234,
    "started_at": "2026-11-22T10:00:00Z"
  }
}
```
Fields Twitch does not return (e.g. when offline) are `null`.

`POST /api/users/{user_id}/streamers`
```json
{ "username": "ninja" }
```
```json
{
  "success": true,
  "message": "Favorite streamer added successfully",
  "data": {
    "user_id": "6f1c0c3e-...",
    "twitch_id": "19571641",
    "username": "ninja",
    "display_name": "Ninja",
    "profile_image_url": "https://static-cdn.jtvnw.net/...",
    "added_at": "2026-11-22T10:05:00Z"
  }
}
```
