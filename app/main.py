import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)

DATABASE = Path(__file__).resolve().parent.parent / "recipes.db"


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


def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password)


def verify_password(stored_hash: str, candidate_password: str) -> bool:
    return check_password_hash(stored_hash, candidate_password)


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

    password_hash = hash_password(password)
    db = get_db()

    try:
        cursor = db.execute(
            """
            INSERT INTO users (username, email, password_hash)
            VALUES (?, ?, ?)
            """,
            (username.strip(), email.strip(), password_hash),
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

    db = get_db()

    user = db.execute(
        """
        SELECT id, username, email, password_hash
        FROM users
        WHERE username = ?
        """,
        (username.strip(),),
    ).fetchone()

    if user is None or not verify_password(user["password_hash"], password):
        return jsonify({"error": "invalid credentials"}), 401

    return jsonify(
        {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
        }
    ), 200
