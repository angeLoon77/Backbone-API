# Backbone API

Cloud-hosted RESTful backend powering the **Backbone** workout and personal record (PR) tracking ecosystem. Built with Python and Flask, it serves as the centralized business logic and persistence layer for the **Backbone-APP** client.

---

## What It Does

- **User & Session Management:** Handles account registration with hashed credentials and issues stateless JWT tokens for session authentication.
- **Exercise & PR Tracking:** Stores, retrieves, and deletes personal records and exercise entries per user.
- **Parser Telemetry:** Captures unstructured workout log strings that fail client-side parsing (`/parser-failures`) to support ongoing parser improvements.
- **Strict Data Isolation:** Scopes every database query to the authenticated user's token ID, preventing cross-user data access.

---

## How It Works

1. **Client Request:** The cross-platform Flet application (**Backbone-APP**) sends JSON payloads over HTTPS to the API hosted on **Render**.
2. **Stateless Authentication:** After authenticating via `/login`, the client attaches `Authorization: Bearer <access_token>` to subsequent requests. The Flask backend verifies the JWT signature using a server-side secret key before processing any route.
3. **Database Isolation:** Clients never interact directly with the database. Validated requests are translated by the API into parameterized queries against a managed **PostgreSQL** instance on **Neon**.
4. **Containerized Runtime:** The entire Flask service runs inside a **Docker** container on Render, keeping runtime dependencies and environment configuration isolated in the cloud.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Language** | Python 3 |
| **Web Framework** | Flask (REST API) |
| **Database** | PostgreSQL (Neon) |
| **Authentication** | JWT (JSON Web Tokens) |
| **Containerization** | Docker |
| **Cloud Hosting** | Render |

---

## API Endpoints

Protected routes require a valid JWT token in the request header:

```http
Authorization: Bearer <access_token>
```

### Authentication

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/register` | No | Registers a new user account with hashed credentials. |
| `POST` | `/login` | No | Validates credentials and returns a JWT access token. |

### Workouts & Diagnostics

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/exercises` | Yes | Lists all exercises registered by the authenticated user. |
| `GET` | `/prs` | Yes | Retrieves the authenticated user's personal record history. |
| `POST` | `/prs` | Yes | Logs a new personal record entry for an exercise. |
| `DELETE` | `/exercises/<id>/prs` | Yes | Deletes personal records linked to a specific exercise ID. |
| `POST` | `/parser-failures` | Yes | Logs unstructured workout text parsing failures for diagnostics. |

---

## Related Repository

- **Backbone** [Backbone-APP](https://github.com/angeLoon77/Backbone-APP) — Cross-platform workout and PR tracker built with Python and Flet.