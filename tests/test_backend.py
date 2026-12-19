"""Exercise the services with a private SQLite file in a fresh process."""

import os
import secrets
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash

folder = tempfile.TemporaryDirectory()
os.environ.pop("POSTGRES_HOST", None)
os.environ.update(
    PYTHON_DOTENV_DISABLED="1",
    JWT_SECRET=secrets.token_hex(32),
    INTERNAL_SERVICE_TOKEN=secrets.token_hex(32),
    RECIPE_BOX_DB=str(Path(folder.name) / "test.db"),
)

from hosted import application, users
from services.database import User, Recipe, engine
from services.migrate import upgrade


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        upgrade()
        upgrade()

    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        folder.cleanup()

    def setUp(self):
        self.client = application.test_client()
        self.name = secrets.token_hex(8)
        self.login = dict(username=self.name, password=secrets.token_hex(12))
        self.signup = dict(self.login, email=self.name + "@example.com")

    def register(self):
        response = self.client.post("/register", json=self.signup)
        self.assertEqual(response.status_code, 201)
        token = self.client.post("/login", json=self.login).json["token"]
        self.auth = {"Authorization": "Bearer " + token}

    def test_storage_warning(self):
        for flag, expected in [("true", True), ("false", False)]:
            with patch.dict(os.environ, RENDER=flag):
                page = self.client.get("/").get_data(as_text=True)
                self.assertEqual("Accounts and recipes reset" in page, expected)

    def test_password_and_role(self):
        self.register()
        with Session(engine) as session:
            user = session.scalar(select(User).filter_by(username=self.name))
            self.assertEqual(user.role, "user")
            self.assertNotEqual(user.password_hash, self.login["password"])
            self.assertTrue(
                check_password_hash(user.password_hash, self.login["password"])
            )
        for role, status in [("user", 403), ("admin", 200), ("user", 403)]:
            result = users.test_cli_runner().invoke(args=["set-role", self.name, role])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(
                self.client.get("/admin/stats", headers=self.auth).status_code, status
            )

    def test_expired_and_missing_expiry(self):
        self.register()
        claims = jwt.decode(
            self.auth["Authorization"].split()[1],
            os.environ["JWT_SECRET"],
            algorithms=["HS256"],
        )
        for exp in [1, None]:
            claims["exp"] = exp
            if exp is None:
                del claims["exp"]
            token = jwt.encode(claims, os.environ["JWT_SECRET"], algorithm="HS256")
            for path in ["/profile", "/recipes", "/admin/stats"]:
                self.assertEqual(
                    self.client.get(
                        path, headers={"Authorization": "Bearer " + token}
                    ).status_code,
                    401,
                )

    def test_validation(self):
        for body in [
            [],
            ["x"],
            {},
            dict(self.signup, role="admin"),
            dict(self.signup, email="invalid"),
            dict(self.signup, password="1234567"),
        ]:
            self.assertEqual(self.client.post("/register", json=body).status_code, 400)
        self.signup["password"] = self.login["password"] = "12345678"
        self.register()
        for body in [
            {"title": []},
            {"instructions": None},
            {"title": "x" * 161},
            {"instructions": " " * 8},
        ]:
            self.assertEqual(
                self.client.post("/recipes", json=body, headers=self.auth).status_code,
                400,
            )
        self.assertIn("error", self.client.get("/unknown").json)
        self.assertEqual(self.client.post("/health").status_code, 405)

    def test_foreign_key(self):
        with Session(engine) as session:
            session.add(Recipe(user_id=-1, title="Unowned", instructions="Test"))
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_pagination(self):
        self.register()
        for i in range(21):
            self.assertEqual(
                self.client.post(
                    "/recipes",
                    headers=self.auth,
                    json={"title": str(i), "instructions": "Mix"},
                ).status_code,
                201,
            )
        self.assertEqual(
            self.client.get("/profile", headers=self.auth).json["next_page"], 2
        )
        last = self.client.get("/recipes?page=2", headers=self.auth)
        self.assertEqual([r["title"] for r in last.json], ["20"])
        for query in ["page=0", "per_page=101", "page=x", "per_page=-1"]:
            self.assertEqual(
                self.client.get("/recipes?" + query, headers=self.auth).status_code, 400
            )
