import hmac
import os
import sqlite3

from flask import Flask, g, jsonify, request

from services.common import ROOT, decode_token, require_env

app = Flask(__name__)

JWT_SECRET = require_env("JWT_SECRET")
INTERNAL_SERVICE_TOKEN = require_env("INTERNAL_SERVICE_TOKEN")
DATABASE = os.getenv("RECIPES_DB", str(ROOT / "recipes_service.db"))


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


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS recipes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            username TEXT NOT NULL,
            title TEXT NOT NULL,
            instructions TEXT NOT NULL
        )
        """
    )
    db.commit()
    db.close()


init_db()


@app.before_request
def check_callers():
    # Check 1: the caller must be a trusted service, not a client going direct.
    sent = request.headers.get("X-Internal-Service-Token", "")

    if not hmac.compare_digest(sent, INTERNAL_SERVICE_TOKEN):
        return jsonify({"error": "Forbidden"}), 403

    # Check 2: the request must carry a valid user JWT signed with the shared secret.
    payload = decode_token(request.headers.get("Authorization"), JWT_SECRET)

    if payload is None or not payload.get("sub"):
        return jsonify({"error": "Invalid or missing token"}), 401

    g.user_id = str(payload["sub"])
    g.username = payload.get("username")


def as_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "instructions": row["instructions"],
        "user_id": row["user_id"],
        "username": row["username"],
    }


def find_own(recipe_id):
    # The token's subject is the only ownership input. A recipe that is not
    # the caller's looks the same as one that does not exist.
    return get_db().execute(
        "SELECT * FROM recipes WHERE id = ? AND user_id = ?",
        (recipe_id, g.user_id),
    ).fetchone()


@app.post("/recipes")
def create_recipe():
    data = request.get_json(silent=True) or {}

    title = data.get("title")
    instructions = data.get("instructions")

    if not title or not instructions:
        return jsonify({"error": "title and instructions are required"}), 400

    db = get_db()
    cursor = db.execute(
        "INSERT INTO recipes (user_id, username, title, instructions) VALUES (?, ?, ?, ?)",
        (g.user_id, g.username, title, instructions),
    )
    db.commit()

    return jsonify(as_dict(find_own(cursor.lastrowid))), 201


@app.get("/recipes")
def list_recipes():
    rows = get_db().execute(
        "SELECT * FROM recipes WHERE user_id = ? ORDER BY id",
        (g.user_id,),
    ).fetchall()

    return jsonify([as_dict(row) for row in rows]), 200


@app.get("/recipes/<int:recipe_id>")
def get_recipe(recipe_id):
    recipe = find_own(recipe_id)

    if recipe is None:
        return jsonify({"error": "Recipe not found"}), 404

    return jsonify(as_dict(recipe)), 200


@app.put("/recipes/<int:recipe_id>")
def update_recipe(recipe_id):
    recipe = find_own(recipe_id)

    if recipe is None:
        return jsonify({"error": "Recipe not found"}), 404

    data = request.get_json(silent=True) or {}

    title = data.get("title", recipe["title"])
    instructions = data.get("instructions", recipe["instructions"])

    db = get_db()
    db.execute(
        "UPDATE recipes SET title = ?, instructions = ? WHERE id = ? AND user_id = ?",
        (title, instructions, recipe_id, g.user_id),
    )
    db.commit()

    return jsonify(as_dict(find_own(recipe_id))), 200


@app.delete("/recipes/<int:recipe_id>")
def delete_recipe(recipe_id):
    if find_own(recipe_id) is None:
        return jsonify({"error": "Recipe not found"}), 404

    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, g.user_id))
    db.commit()

    return jsonify({"message": "Recipe deleted"}), 200


if __name__ == "__main__":
    app.run(port=5002)
