import sqlite3
from datetime import datetime, timedelta, timezone

import jwt
from flask import Flask, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from services.common import decode_token, require_env
from services.users_db import DATABASE, init_db

app = Flask(__name__)

JWT_SECRET = require_env("JWT_SECRET")
MIN_PASSWORD_LENGTH = 8
init_db()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row

    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)

    if db is not None:
        db.close()


@app.post("/register")
def register():
    data = request.get_json(silent=True) or {}

    username = data.get("username")
    email = data.get("email")
    password = data.get("password")

    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required"}), 400

    if not isinstance(email, str) or not email.strip():
        return jsonify({"error": "email is required"}), 400

    if not isinstance(password, str) or not password:
        return jsonify({"error": "password is required"}), 400

    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(
            {"error": f"password must be at least {MIN_PASSWORD_LENGTH} characters"}
        ), 400

    db = get_db()

    try:
        cursor = db.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username.strip(), email.strip(), generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "username or email already exists"}), 409

    return (
        jsonify(
            {
                "id": cursor.lastrowid,
                "username": username.strip(),
                "email": email.strip(),
            }
        ),
        201,
    )


@app.post("/login")
def login():
    data = request.get_json(silent=True) or {}

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required"}), 400

    if not isinstance(password, str) or not password:
        return jsonify({"error": "password is required"}), 400

    user = get_db().execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()

    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "invalid credentials"}), 401

    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }

    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")

    return jsonify({"token": token}), 200


@app.get("/users/me")
def me():
    payload = decode_token(request.headers.get("Authorization"), JWT_SECRET)

    if payload is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    user = get_db().execute(
        "SELECT id, username, email FROM users WHERE id = ?",
        (payload.get("sub"),),
    ).fetchone()

    if user is None:
        return jsonify({"error": "User not found"}), 404

    return jsonify(
        {"id": user["id"], "username": user["username"], "email": user["email"]}
    ), 200


if __name__ == "__main__":
    app.run(port=5001)
