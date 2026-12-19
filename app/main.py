import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)

load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET")

if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is not configured")

app.config["JWT_SECRET_KEY"] = JWT_SECRET

DATABASE = Path(__file__).resolve().parent.parent / "recipes.db"


# -------------------------
# Database
# -------------------------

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


# -------------------------
# Password helpers
# -------------------------

def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password)


def verify_password(stored_hash: str, candidate_password: str) -> bool:
    return check_password_hash(stored_hash, candidate_password)


# -------------------------
# Auth helper
# -------------------------

def get_authenticated_user():
    """
    Returns (user_id, username) if the request has a valid Bearer token,
    or (None, None) if it does not.
    """
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        return None, None

    parts = auth_header.split()

    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None, None

    token = parts[1]

    try:
        payload = jwt.decode(
            token,
            app.config["JWT_SECRET_KEY"],
            algorithms=["HS256"],
        )
    except jwt.PyJWTError:
        return None, None

    return payload.get("sub"), payload.get("username")


# -------------------------
# Ownership helper
# -------------------------

def ensure_owner(recipe, user_id):
    """
    Returns None if the authenticated user owns the recipe.
    Returns a Flask (response, status) tuple with 403 otherwise.
    """
    if str(recipe["user_id"]) != str(user_id):
        return jsonify({"error": "Forbidden"}), 403
    return None


# -------------------------
# Register
# -------------------------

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
            (
                username.strip(),
                email.strip(),
                password_hash,
            ),
        )

        db.commit()

    except sqlite3.IntegrityError:
        return jsonify(
            {"error": "username or email already exists"}
        ), 409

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


# -------------------------
# Login
# -------------------------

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

    if user is None or not verify_password(
        user["password_hash"],
        password,
    ):
        return jsonify({"error": "invalid credentials"}), 401

    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }

    token = jwt.encode(
        payload,
        app.config["JWT_SECRET_KEY"],
        algorithm="HS256",
    )

    return jsonify({"token": token}), 200


# -------------------------
# Temporary recipe storage
# -------------------------

recipes = []


def find_recipe(recipe_id: int):
    for recipe in recipes:
        if recipe["id"] == recipe_id:
            return recipe
    return None


# -------------------------
# Create recipe
# -------------------------

@app.route("/recipes", methods=["POST"])
def create_recipe():
    user_id, username = get_authenticated_user()

    if user_id is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    data = request.get_json(silent=True) or {}

    title = data.get("title")
    instructions = data.get("instructions")

    if not title or not instructions:
        return jsonify(
            {"error": "title and instructions are required"}
        ), 400

    recipe = {
        "id": len(recipes) + 1,
        "title": title,
        "instructions": instructions,
        "user_id": user_id,
        "username": username,
    }

    recipes.append(recipe)

    return jsonify(recipe), 201


# -------------------------
# List recipes (only the caller's own)
# -------------------------

@app.route("/recipes", methods=["GET"])
def list_recipes():
    user_id, _ = get_authenticated_user()

    if user_id is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    own_recipes = [
        r for r in recipes if str(r["user_id"]) == str(user_id)
    ]

    return jsonify(own_recipes), 200


# -------------------------
# Get a single recipe
# -------------------------

@app.route("/recipes/<int:recipe_id>", methods=["GET"])
def get_recipe(recipe_id):
    user_id, _ = get_authenticated_user()

    if user_id is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    recipe = find_recipe(recipe_id)

    if recipe is None:
        return jsonify({"error": "Recipe not found"}), 404

    forbidden = ensure_owner(recipe, user_id)
    if forbidden is not None:
        return forbidden

    return jsonify(recipe), 200


# -------------------------
# Update a recipe
# -------------------------

@app.route("/recipes/<int:recipe_id>", methods=["PUT"])
def update_recipe(recipe_id):
    user_id, _ = get_authenticated_user()

    if user_id is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    recipe = find_recipe(recipe_id)

    if recipe is None:
        return jsonify({"error": "Recipe not found"}), 404

    forbidden = ensure_owner(recipe, user_id)
    if forbidden is not None:
        return forbidden

    data = request.get_json(silent=True) or {}

    if "title" in data:
        recipe["title"] = data["title"]

    if "instructions" in data:
        recipe["instructions"] = data["instructions"]

    return jsonify(recipe), 200


# -------------------------
# Delete a recipe
# -------------------------

@app.route("/recipes/<int:recipe_id>", methods=["DELETE"])
def delete_recipe(recipe_id):
    user_id, _ = get_authenticated_user()

    if user_id is None:
        return jsonify({"error": "Invalid or missing token"}), 401

    recipe = find_recipe(recipe_id)

    if recipe is None:
        return jsonify({"error": "Recipe not found"}), 404

    forbidden = ensure_owner(recipe, user_id)
    if forbidden is not None:
        return forbidden

    recipes.remove(recipe)

    return jsonify({"message": "Recipe deleted"}), 200


if __name__ == "__main__":
    app.run(debug=True)
