"""Check the deployed contract using two temporary demo accounts."""

import argparse
import secrets

import requests


def verify(base):
    def check(method, path, expected, token=None, body=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        res = requests.request(
            method, base + path, headers=headers, json=body, timeout=90
        )
        print(method, path, res.status_code)
        if res.status_code != expected:
            raise RuntimeError(f"Expected {expected} for {method} {path}")
        if expected >= 400:
            assert isinstance(res.json()["error"], str)
        return res

    def account():
        username = "sample" + secrets.token_hex(6)
        login = dict(username=username, password=secrets.token_urlsafe(20))
        register = dict(login, email=username + "@example.com")
        check("POST", "/register", 400, body=dict(register, role="admin"))
        check("POST", "/register", 201, body=register)
        check("POST", "/register", 409, body=register)
        return check("POST", "/login", 200, body=login).json()["token"]

    assert check("GET", "/health", 200).json() == {"status": "ok"}
    check("GET", "/admin/stats", 401)
    check("GET", "/recipes", 401)
    owner, other = account(), account()
    check("GET", "/admin/stats", 403, owner)
    check("GET", "/recipes?page=0", 400, owner)
    check("POST", "/recipes", 400, owner, {"title": "  ", "instructions": "Test"})
    paths = []
    try:
        for title in ["Tea", "Coffee"]:
            data = {"title": title, "instructions": "Brew."}
            item = check("POST", "/recipes", 201, owner, data).json()
            path = "/recipes/" + str(item["id"])
            paths.append(path)
            assert check("GET", path, 200, owner).json() == item
        assert check("GET", "/recipes", 200, other).json() == []
        for method in ["GET", "PUT", "DELETE"]:
            res = check(
                method,
                path,
                404,
                other,
                {"title": "Changed"} if method == "PUT" else None,
            )
            assert res.json() == {"error": "Recipe not found"}
        assert check("GET", path, 200, owner).json() == item
        check("PUT", path, 400, owner, {"user_id": "2"})
        updated = check("PUT", path, 200, owner, {"title": "Iced coffee"}).json()
        assert updated["title"] == "Iced coffee"
        first = check("GET", "/recipes?per_page=1", 200, owner)
        assert first.headers["X-Next-Page"] == "2" and first.json()[0]["title"] == "Tea"
        second = check("GET", "/recipes?page=2&per_page=1", 200, owner)
        assert "X-Next-Page" not in second.headers and second.json() == [updated]
        profile = check("GET", "/profile", 200, owner).json()
        assert not profile["partial"] and profile["recipes"] == first.json() + [updated]
    finally:
        for path in paths:
            check("DELETE", path, 200, owner)
            check("GET", path, 404, owner)
    print("Health, authentication, roles, ownership, CRUD and pagination passed.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8080")
    verify(parser.parse_args().base.rstrip("/"))
