import os
import datetime
import math
import re
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from online_database import (
    register_user, login_user, get_prs, add_pr, delete_pr, get_exercises,
    get_prs_by_muscle_group, delete_prs_by_exercise,log_parser_failure,
    get_user_language, update_user_language
)
from dotenv import load_dotenv
from itsdangerous import URLSafeTimedSerializer, BadSignature

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY not found on .env")

serializer = URLSafeTimedSerializer(SECRET_KEY)
TOKEN_MAX_AGE = 60 * 60 * 24 * 30  # 30 days in seconds

def create_token(user_id):
    return serializer.dumps(user_id)

def get_user_id_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[len("Bearer "):]
    try:
        return serializer.loads(token, max_age=TOKEN_MAX_AGE)
    except BadSignature:
        return None

app = Flask(__name__)

# Render sits behind a reverse proxy, so request.remote_addr would be the proxy's IP
# (the same for every user). ProxyFix makes Flask read the real client IP from the
# X-Forwarded-For header. x_for=1 means "trust exactly one proxy layer": trusting more
# than there really are would let clients spoof their IP and dodge the rate limit.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

def rate_limit_key():
    """Decide WHO is making the request, so each person gets their own counter.

    - Valid token  -> count per user ("user:7"), fair even if many users share an IP.
    - No/invalid token -> count per IP address as a fallback.
    The key must be a string, so the numeric user id is converted with an f-string.
    """
    user_id = get_user_id_from_request()
    if user_id is not None:
        return f"user:{user_id}"
    return get_remote_address()

limiter = Limiter(
    key_func=rate_limit_key,
    app=app,
    default_limits=["200 per hour"],  # general ceiling for every route without its own limit
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://")          # counters live in RAM: reset on restart, not shared between workers
)

@app.errorhandler(429)
def too_many_requests(e):
    return jsonify({"error": "Too many requests, try again later"}), 429

# Endpoint to register a new user

@app.post("/register")
@limiter.limit("5 per hour", key_func=get_remote_address)  # no token here, so limit by IP only
def register():
    data = request.get_json(silent=True) or {}
    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid input: username and password must be strings"}), 400
    if len(username.strip()) < 3 or len(password) < 6:
        return jsonify({"error": "Invalid input: Username needs 3+ characters and Password 6+"}), 400
    try:
        user_id = register_user(username, password)
    except ValueError as e:
        return jsonify({"error": str(e)}), 409

    return jsonify({"user_id": user_id}), 201

# Endpoint to login a user and return a token and preferred language

@app.post("/login")
@limiter.limit("5 per minute", key_func=get_remote_address)  # slows down brute-force password guessing
def login():
    data = request.get_json(silent=True) or {}
    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid input: username and password must be strings"}), 400
    user_id = login_user(username, password)
    if user_id is None:
        return jsonify({"error": "Invalid username or password"}), 401

    return jsonify({
        "token": create_token(user_id),
        "preferred_language": get_user_language(user_id)
    }), 200

@app.get("/exercises")
def list_exercises():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(get_exercises()), 200

# Endpoint to list PRs for the current user

@app.get("/prs")
def list_prs():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(get_prs(user_id)), 200

# Endpoint to list PRs by muscle group

@app.get("/prs/group/<muscle_group>")
def list_prs_by_group(muscle_group):
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    rows = get_prs_by_muscle_group(user_id, muscle_group)
    return jsonify([
        {"name": name, "weight": weight, "reps": reps, "date": date.isoformat()}
        for name, weight, reps, date in rows
    ]), 200

# Endpoint to create a new PR

@app.post("/prs")
def create_pr():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    exercise_id = data.get("exercise_id")
    weight = data.get("weight")
    reps = data.get("reps")
    raw_date = data.get("date")

    if raw_date is None:
        date = datetime.date.today().isoformat()
    else:
        if not isinstance(raw_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            return jsonify({"error": "date must be a string (YYYY-MM-DD)"}), 400
        try:
            datetime.date.fromisoformat(raw_date)
        except ValueError:
            return jsonify({"error": "invalid calendar date"}), 400
        date = raw_date

    if (
        isinstance(exercise_id, bool)
        or not isinstance(exercise_id, int)
        or isinstance(reps, bool)
        or not isinstance(reps, int)
    ):
        return jsonify({"error": "exercise_id and reps must be integers"}), 400
    if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight):
        return jsonify({"error": "weight must be a finite number"}), 400
    if weight < 0 or reps <= 0 or reps > 99:
        return jsonify({"error": "weight must be 0 or more and reps between 1 and 99"}), 400

    try:
        pr_id = add_pr(user_id, exercise_id, weight, reps, date)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify({"pr_id": pr_id}), 201

MAX_RAW_TEXT = 10_000
MAX_REASON = 200

# Endpoint to log parser failures

@app.post("/parser-failures")
@limiter.limit("20 per hour")  # uses rate_limit_key: per user, or per IP if the token is invalid
def post_parser_failure():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    raw_text = data.get("raw_text")
    reason = data.get("reason")

    if not isinstance(raw_text, str) or not isinstance(reason, str):
        return jsonify({"error": "raw_text and reason must be strings"}), 400
    if not raw_text.strip() or not reason.strip():
        return jsonify({"error": "raw_text and reason must not be empty"}), 400
    if "\x00" in raw_text or "\x00" in reason:
        return jsonify({"error": "invalid characters"}), 400
    if len(raw_text) > MAX_RAW_TEXT or len(reason) > MAX_REASON:
        return jsonify({"error": "payload too large"}), 413

    try:
        log_parser_failure(user_id, raw_text, reason)
    except Exception:
        app.logger.exception("failed to log parser failure")
        return jsonify({"error": "internal error"}), 500

    return jsonify({"logged": True}), 201

# DELETE endpoints for PRs

@app.delete("/prs/<int:pr_id>")
def remove_pr(pr_id):
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    if not delete_pr(pr_id, user_id):
        return jsonify({"error": "PR not found"}), 404
    return jsonify({"deleted": True}), 200

@app.delete("/exercises/<int:exercise_id>/prs")
def remove_prs_by_exercise(exercise_id):
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    deleted = delete_prs_by_exercise(user_id, exercise_id)
    return jsonify({"deleted": deleted}), 200

ALLOWED_LANGUAGES = {"en","de","pt"}

@app.patch("/users/language")
def set_user_language():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    language = data.get("language")
    if not isinstance(language, str):
        return jsonify({"error": "language must be a string"}), 400

    language = language.strip().lower()
    if language not in ALLOWED_LANGUAGES:
        return jsonify({"error": "Unsupported language"}), 400

    update_user_language(user_id, language)
    return jsonify({"preferred_language": language}), 200

# Health check endpoint

@app.get("/health")
def health():
    return jsonify({"status": "ok"})

# Endpoint to get the current user's ID and preferred language

@app.get("/me")
def me():
    user_id = get_user_id_from_request()
    if user_id is None:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({
        "user_id": user_id,
        "preferred_language": get_user_language(user_id)
    }), 200


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG") == "1"
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=debug)