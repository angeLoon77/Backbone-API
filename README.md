# Backbone API

Cloud-hosted RESTful backend powering the **Backbone** workout and personal record (PR) tracking ecosystem. Built with Python and Flask, it serves as the centralized business logic, validation, and persistence layer for the **Backbone-APP** client.

---

## What It Does

- **User & Session Management:** Handles account registration with hashed credentials, issues signed stateless tokens (30-day expiration), and stores each user's preferred language (`en`, `de`, `pt`).
- **Exercise & PR Tracking:** Serves the exercise catalog and stores, retrieves, filters (by muscle group), and deletes personal records per user.
- **Parser Telemetry:** Captures unstructured workout log strings that fail client-side parsing (`/parser-failures`) to support ongoing parser improvements.
- **Strict Data Isolation & Validation:** Scopes user-specific queries to the authenticated token's user ID, enforces payload validation, and protects routes with rate limiting.

---

## How It Works

1. **Client Request:** The cross-platform Flet application (**Backbone-APP**) sends JSON payloads over HTTPS to the API hosted on **Render**.
2. **Stateless Authentication:** After authenticating via `/login`, the client attaches `Authorization: Bearer <access_token>` to subsequent requests. The Flask backend verifies the token signature and 30-day max age with **`itsdangerous`** (`URLSafeTimedSerializer`) using a server-side `SECRET_KEY` before processing protected routes.
3. **Rate Limiting & Proxy Handling:** Behind Render's reverse proxy, **Werkzeug** `ProxyFix` (`x_for=1`) resolves the real client IP. **Flask-Limiter** tracks requests per authenticated user ID (or by IP when there is no valid token) and returns HTTP `429` when a ceiling is reached.
4. **Database Isolation:** Clients never interact directly with the database. Validated requests are forwarded to `online_database.py`, which talks to a managed **PostgreSQL** instance on **Neon**.
5. **Containerized Runtime:** The Flask service runs inside a **Docker** container on Render, keeping runtime dependencies and environment configuration isolated in the cloud.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Language** | Python 3 |
| **Web Framework** | Flask (REST API) |
| **Database** | PostgreSQL (Neon) / `psycopg2` |
| **Authentication** | Signed timed Bearer tokens (`itsdangerous`) + `bcrypt` |
| **Rate Limiting** | Flask-Limiter + Werkzeug (`ProxyFix`) |
| **Configuration** | `python-dotenv` |
| **Containerization** | Docker |
| **Cloud Hosting** | Render |

---

## API Endpoints

Protected routes require a valid Bearer token in the request header:

```http
Authorization: Bearer <access_token>
```

### Authentication & Account

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/register` | No | Registers a new user account (`username` 3+ chars, `password` 6+ chars). Returns `201` with `user_id`, or `409` if the username already exists. |
| `POST` | `/login` | No | Validates credentials and returns a signed `token` and the user's `preferred_language` (`401` on invalid credentials). |
| `GET` | `/me` | Yes | Returns the authenticated user's `user_id` and `preferred_language`. |
| `PATCH` | `/users/language` | Yes | Updates the user's preferred language (`en`, `de`, or `pt`). |

### Exercises, PRs & Diagnostics

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/exercises` | Yes | Returns the exercise catalog. |
| `GET` | `/prs` | Yes | Retrieves the authenticated user's personal records. |
| `GET` | `/prs/group/<muscle_group>` | Yes | Retrieves the user's personal records filtered by muscle group (`date` in ISO format). |
| `POST` | `/prs` | Yes | Logs a PR (`exercise_id` int, finite `weight >= 0`, `reps` 1–99, optional `date` as `YYYY-MM-DD`, defaulting to today). |
| `DELETE` | `/prs/<int:pr_id>` | Yes | Deletes a single PR owned by the authenticated user (`404` if not found). |
| `DELETE` | `/exercises/<int:exercise_id>/prs` | Yes | Deletes all PRs linked to a specific exercise ID for the authenticated user. |
| `POST` | `/parser-failures` | Yes | Logs workout text parsing failures (`raw_text` up to 10,000 chars, `reason` up to 200 chars; rejects empty strings and null bytes; `413` if oversized). |
| `GET` | `/health` | No | Health check endpoint returning `{"status": "ok"}`. |

---

## Rate Limiting

| Route | Limit | Counted By |
| :--- | :--- | :--- |
| `POST /login` | 5 per minute | Client IP |
| `POST /register` | 5 per hour | Client IP |
| `POST /parser-failures` | 20 per hour | Authenticated user (IP fallback if token is invalid) |
| All other routes | 200 per hour | Authenticated user (IP fallback if token is invalid) |

Exceeding a limit returns HTTP `429` with `{"error": "Too many requests, try again later"}`. By default, counters are stored in memory (`memory://`), so they reset on server restart unless a persistent backend is set via `RATE_LIMIT_STORAGE_URI`.

---

## Environment Variables

Loaded via `python-dotenv`:

| Variable | Required | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | Yes | — | Secret used by `itsdangerous` to sign and verify access tokens (raises `RuntimeError` if missing). |
| `RATE_LIMIT_STORAGE_URI` | No | `memory://` | Storage backend URI for Flask-Limiter counters. |
| `PORT` | No | `5000` | Port used when running the Flask app directly. |
| `FLASK_DEBUG` | No | — | Set to `1` to enable Flask debug mode locally. |

Database connection variables are configured separately in `online_database.py`.

---

## Related Repository

- [Backbone-APP](https://github.com/angeLoon77/Backbone-APP) — Cross-platform workout and PR tracker built with Python and Flet.