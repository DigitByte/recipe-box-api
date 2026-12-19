import os

import requests
from flask import Flask, Response, jsonify, request, render_template

from services.common import require_env

app = Flask(__name__)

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

    local = app.config.get("LOCAL_SERVICES")
    if local:
        from werkzeug.wrappers import Request

        service = local["recipes" if internal else "users"]
        with Request.from_values(path, method=request.method, headers=headers,
                                 data=request.get_data()) as subrequest:
            return Response.from_app(service, subrequest.environ, buffered=True)

    upstream = requests.request(
        request.method,
        base_url + path,
        headers=headers,
        data=request.get_data(),
        timeout=TIMEOUT,
    )
    return Response(upstream.content, status=upstream.status_code,
                    content_type=upstream.headers.get("Content-Type"))


def forward(base_url, path, name, internal=False):
    try:
        upstream = call(base_url, path, internal)
    except requests.exceptions.Timeout:
        return jsonify({"error": f"{name} service timed out"}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({"error": f"{name} service unavailable"}), 503

    return upstream


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.post("/register")
def register():
    return forward(USERS_URL, "/register", "users")


@app.post("/login")
def login():
    return forward(USERS_URL, "/login", "users")


@app.route("/recipes", methods=["GET", "POST"])
def recipes():
    return forward(RECIPES_URL, "/recipes", "recipes", internal=True)


@app.route("/recipes/<int:recipe_id>", methods=["GET", "PUT", "DELETE"])
def recipe(recipe_id):
    return forward(RECIPES_URL, f"/recipes/{recipe_id}", "recipes", internal=True)


@app.get("/profile")
def profile():
    try:
        user_response = call(USERS_URL, "/users/me")
    except requests.exceptions.Timeout:
        return jsonify({"error": "users service timed out"}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "users service unavailable"}), 503

    if user_response.status_code != 200:
        return user_response

    body = {"user": user_response.get_json(), "recipes": None, "partial": True, "missing": ["recipes"]}

    try:
        recipes_response = call(RECIPES_URL, "/recipes", internal=True)
    except requests.exceptions.RequestException:
        return jsonify(body), 200

    if recipes_response.status_code == 200:
        body["recipes"] = recipes_response.get_json()
        body["partial"] = False
        body["missing"] = []

    return jsonify(body), 200


if __name__ == "__main__":
    app.run(port=5000)
