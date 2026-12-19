import hmac
from flask import g, jsonify, request
from sqlalchemy import select
from werkzeug.exceptions import BadRequest, NotFound

from services.common import create_app, json_fields, login_required, require_env
from services.database import db, close_session, User, Recipe

app = create_app(__name__)
app.teardown_appcontext(close_session)
INTERNAL_SERVICE_TOKEN = require_env("INTERNAL_SERVICE_TOKEN")


@app.before_request
def check_service():
    sent = request.headers.get("X-Internal-Service-Token", "")
    if not hmac.compare_digest(sent.encode(), INTERNAL_SERVICE_TOKEN.encode()):
        return jsonify(error="Forbidden"), 403


def find_own(recipe_id):
    if recipe_id > 2147483647:
        raise NotFound("Recipe not found")
    recipe = db().scalar(select(Recipe).filter_by(id=recipe_id, user_id=g.user_id))
    if recipe is None:
        raise NotFound("Recipe not found")
    return recipe


def recipe_fields():
    data = json_fields({"title", "instructions"})
    if len(data.get("title", "")) > 160 or len(data.get("instructions", "")) > 20000:
        raise BadRequest("Maximum length is 160 for title and 20000 for instructions")
    return data


@app.post("/recipes")
@login_required
def create_recipe():
    data = recipe_fields()
    if len(data) != 2:
        raise BadRequest("Title and instructions are required")
    if db().get(User, g.user_id) is None:
        return jsonify(error="Invalid or missing token"), 401
    recipe = Recipe(user_id=g.user_id, **data)
    db().add(recipe)
    db().commit()
    return jsonify(recipe.public()), 201


@app.get("/recipes")
@login_required
def list_recipes():
    page = request.args.get("page", "1")
    size = request.args.get("per_page", "20")
    if not page.isascii() or not page.isdigit() or len(page) > 7 or int(page) < 1:
        raise BadRequest("page must be a positive integer up to 9999999")
    if (
        not size.isascii()
        or not size.isdigit()
        or len(size) > 3
        or not 1 <= int(size) <= 100
    ):
        raise BadRequest("per_page must be between 1 and 100")
    page, size = int(page), int(size)
    query = select(Recipe).filter_by(user_id=g.user_id).order_by(Recipe.id)
    rows = db().scalars(query.offset((page - 1) * size).limit(size + 1)).all()
    response = jsonify([r.public() for r in rows[:size]])
    if len(rows) > size:
        response.headers["X-Next-Page"] = str(page + 1)
    return response


@app.get("/recipes/<int:recipe_id>")
@login_required
def get_recipe(recipe_id):
    return jsonify(find_own(recipe_id).public())


@app.put("/recipes/<int:recipe_id>")
@login_required
def update_recipe(recipe_id):
    recipe = find_own(recipe_id)
    data = recipe_fields()
    recipe.title = data.get("title", recipe.title)
    recipe.instructions = data.get("instructions", recipe.instructions)
    db().commit()
    return jsonify(recipe.public())


@app.delete("/recipes/<int:recipe_id>")
@login_required
def delete_recipe(recipe_id):
    db().delete(find_own(recipe_id))
    db().commit()
    return jsonify(message="Recipe deleted")


if __name__ == "__main__":
    app.run(port=5002)
