import os
from functools import wraps
from pathlib import Path

import jwt
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def require_env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not configured")
    return value


class Config:
    MAX_CONTENT_LENGTH = 128 * 1024
    TOKEN_MINUTES = 15


def create_app(name, config=None):
    app = Flask(name)
    app.config.from_object(Config)
    app.config.update(config or {})

    @app.errorhandler(HTTPException)
    def http_error(exc):
        response = exc.get_response()
        response.data = app.json.dumps({"error": exc.description})
        response.content_type = "application/json"
        return response

    @app.errorhandler(500)
    def server_error(exc):
        return jsonify(error="Internal server error"), 500

    return app


def decode_token(auth_header, secret):
    parts = (auth_header or "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    try:
        payload = jwt.decode(
            parts[1],
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "username"]},
        )
    except (jwt.PyJWTError, TypeError, ValueError):
        return None
    subject = payload["sub"]
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit():
        return None
    if len(subject) > 10 or not 0 < int(subject) <= 2147483647:
        return None
    return payload


def login_required(view):
    @wraps(view)
    def protected(*args, **kwargs):
        payload = decode_token(
            request.headers.get("Authorization"), require_env("JWT_SECRET")
        )
        if not payload:
            return jsonify(error="Invalid or missing token"), 401
        g.user_id = int(payload["sub"])
        return view(*args, **kwargs)

    return protected


def json_fields(allowed):
    from werkzeug.exceptions import BadRequest

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or data.keys() - allowed:
        raise BadRequest(
            "Expected a JSON object with fields: " + ", ".join(sorted(allowed))
        )
    for key, value in data.items():
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise BadRequest(f"{key} must be a nonempty string")
        if key != "password":
            data[key] = value.strip()
    return data
