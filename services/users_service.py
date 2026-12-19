import click
import jwt
import re
from datetime import datetime, timedelta, timezone
from flask import g, jsonify
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from services.common import create_app, json_fields, login_required, require_env
from services.database import db, close_session, User

app = create_app(__name__)
app.teardown_appcontext(close_session)
JWT_SECRET = require_env("JWT_SECRET")


@app.post("/register")
def register():
    data = json_fields({"username", "email", "password"})
    username = data.get("username", "")
    email = data.get("email", "").lower()
    password = data.get("password", "")
    if not 1 <= len(username) <= 60:
        return jsonify(error="Username must be 1 to 60 characters"), 400
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify(error="Enter a valid email address"), 400
    if not 8 <= len(password) <= 256:
        return jsonify(error="Password must be 8 to 256 characters"), 400

    user = User(
        username=username, email=email, password_hash=generate_password_hash(password)
    )
    db().add(user)
    try:
        db().commit()
    except IntegrityError:
        db().rollback()
        return jsonify(error="Username or email already exists"), 409
    return jsonify(id=user.id, username=user.username, email=user.email), 201


@app.post("/login")
def login():
    data = json_fields({"username", "password", "email"})
    data.pop("email", None)
    if len(data) != 2 or len(data["username"]) > 60 or len(data["password"]) > 256:
        return jsonify(error="Username and password required"), 400
    user = db().scalar(select(User).filter_by(username=data["username"]))
    if user is None or not check_password_hash(user.password_hash, data["password"]):
        return jsonify(error="Invalid credentials"), 401
    payload = dict(
        sub=str(user.id),
        username=user.username,
        exp=datetime.now(timezone.utc) + timedelta(minutes=app.config["TOKEN_MINUTES"]),
    )
    return jsonify(token=jwt.encode(payload, JWT_SECRET, algorithm="HS256"))


@app.get("/users/me")
@login_required
def me():
    user = db().get(User, g.user_id)
    if user is None:
        return jsonify(error="User not found"), 404
    return jsonify(id=user.id, username=user.username, email=user.email)


@app.get("/admin/stats")
@login_required
def stats():
    user = db().get(User, g.user_id)
    if user is None or user.role != "admin":
        return jsonify(error="Forbidden"), 403
    return jsonify(users=db().scalar(select(func.count(User.id))))


@app.cli.command("set-role")
@click.argument("username")
@click.argument("role", type=click.Choice(["user", "admin"]))
def set_role(username, role):
    """Change roles from the server console only."""
    user = db().scalar(select(User).filter_by(username=username))
    if not user:
        raise click.ClickException("Unknown user")
    user.role = role
    db().commit()
    click.echo(f"{username} is now {role}")


if __name__ == "__main__":
    app.run(port=5001)
