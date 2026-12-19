import os
from urllib.parse import urlencode

import requests
from flask import Blueprint, current_app, Response, jsonify, request, render_template

from services.common import create_app as make_app, require_env

routes = Blueprint("gateway", __name__)

INTERNAL_SERVICE_TOKEN = require_env("INTERNAL_SERVICE_TOKEN")
USERS_URL = os.getenv("USERS_URL", "http://127.0.0.1:5001")
RECIPES_URL = os.getenv("RECIPES_URL", "http://127.0.0.1:5002")
TIMEOUT = float(os.getenv("GATEWAY_TIMEOUT", "2"))


def call(base_url, path, internal=False):
    headers = {}

    if request.headers.get("Authorization"):
        headers["Authorization"] = request.headers["Authorization"]

    if request.headers.get("Content-Type"):
        headers["Content-Type"] = request.headers["Content-Type"]

    if internal:
        headers["X-Internal-Service-Token"] = INTERNAL_SERVICE_TOKEN

    if path == "/recipes" and request.method == "GET" and request.path == "/recipes":
        path += "?" + urlencode(request.args)

    local = current_app.config.get("LOCAL_SERVICES")
    if local:
        from werkzeug.wrappers import Request

        service = local["recipes" if internal else "users"]
        with Request.from_values(
            path, method=request.method, headers=headers, data=request.get_data()
        ) as subrequest:
            return Response.from_app(service, subrequest.environ, buffered=True)

    upstream = requests.request(
        request.method,
        base_url + path,
        headers=headers,
        data=request.get_data(),
        timeout=TIMEOUT,
    )
    response = Response(
        upstream.content,
        status=upstream.status_code,
        content_type=upstream.headers.get("Content-Type"),
    )
    if "X-Next-Page" in upstream.headers:
        response.headers["X-Next-Page"] = upstream.headers["X-Next-Page"]
    return response


def forward(base_url, path, name, internal=False):
    try:
        upstream = call(base_url, path, internal)
    except requests.exceptions.Timeout:
        return jsonify({"error": f"{name} service timed out"}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({"error": f"{name} service unavailable"}), 503

    return upstream


@routes.get("/")
def home():
    return render_template("index.html", temporary=os.getenv("RENDER") == "true")


@routes.get("/health")
def health():
    return jsonify(status="ok")


@routes.get("/admin/stats")
def admin_stats():
    return forward(USERS_URL, "/admin/stats", "users")


@routes.post("/register")
def register():
    return forward(USERS_URL, "/register", "users")


@routes.post("/login")
def login():
    return forward(USERS_URL, "/login", "users")


@routes.route("/recipes", methods=["GET", "POST"])
def recipes():
    return forward(RECIPES_URL, "/recipes", "recipes", internal=True)


@routes.route("/recipes/<int:recipe_id>", methods=["GET", "PUT", "DELETE"])
def recipe(recipe_id):
    return forward(RECIPES_URL, f"/recipes/{recipe_id}", "recipes", internal=True)


@routes.get("/profile")
def profile():
    try:
        user_response = call(USERS_URL, "/users/me")
    except requests.exceptions.Timeout:
        return jsonify({"error": "users service timed out"}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "users service unavailable"}), 503

    if user_response.status_code != 200:
        return user_response

    body = {
        "user": user_response.get_json(),
        "recipes": None,
        "partial": True,
        "missing": ["recipes"],
    }

    try:
        recipes_response = call(RECIPES_URL, "/recipes", internal=True)
    except requests.exceptions.RequestException:
        return jsonify(body), 200

    if recipes_response.status_code == 200:
        body["recipes"] = recipes_response.get_json()
        if "X-Next-Page" in recipes_response.headers:
            body["next_page"] = int(recipes_response.headers["X-Next-Page"])
        body["partial"] = False
        body["missing"] = []

    return jsonify(body), 200


def create_app(config=None):
    gateway = make_app(__name__, config)
    gateway.register_blueprint(routes)
    return gateway


app = create_app()


if __name__ == "__main__":
    app.run(port=5000)
