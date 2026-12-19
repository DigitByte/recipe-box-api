import argparse
import uuid

import requests

parser = argparse.ArgumentParser(description="Run the 17 baseline checks against a disposable instance.")
parser.add_argument("base", nargs="?", default="http://127.0.0.1:5000")
parser.add_argument("--gateway", action="store_true", help="require the three documented 404 responses")
args = parser.parse_args()
BASE = args.base.rstrip("/")
SUFFIX = uuid.uuid4().hex[:8]

results = []


def check(name, expected, actual, extra=True):
    ok = actual == expected and extra
    results.append((name, expected, actual, ok))


def post(path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.post(BASE + path, json=body, headers=headers, timeout=10)


def send(method, path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(method, BASE + path, json=body, headers=headers, timeout=10)


def make_user(label):
    body = {
        "username": f"{label}_{SUFFIX}",
        "email": f"{label}_{SUFFIX}@example.com",
        "password": "pw12345678",
    }
    r = post("/register", body)
    token = post("/login", {"username": body["username"], "password": body["password"]}).json()["token"]
    return body, r, token


alice, r, alice_token = make_user("alice")
check("1. register new user", 201, r.status_code)

check("2. register duplicate user", 409, post("/register", alice).status_code)

check("3. register missing email", 400,
      post("/register", {"username": "x" + SUFFIX, "password": "pw"}).status_code)

r = post("/login", {"username": alice["username"], "password": alice["password"]})
check("4. login with right password", 200, r.status_code, "token" in r.json())

check("5. login with wrong password", 401,
      post("/login", {"username": alice["username"], "password": "nope"}).status_code)

bob, _, bob_token = make_user("bob")

recipe = {"title": "Soup", "instructions": "Boil water."}
r = post("/recipes", recipe, alice_token)
check("6. create recipe with token", 201, r.status_code)
rid = r.json().get("id")

check("7. create recipe without token", 401, post("/recipes", recipe).status_code)

check("8. create recipe missing title", 400,
      post("/recipes", {"instructions": "x"}, alice_token).status_code)

r = send("GET", "/recipes", token=alice_token)
rb = send("GET", "/recipes", token=bob_token)
check("9. list shows only own recipes", 200, r.status_code,
      len(r.json()) == 1 and rb.json() == [])

check("10. get own recipe", 200, send("GET", f"/recipes/{rid}", token=alice_token).status_code)

check("11. get someone else's recipe", 403, send("GET", f"/recipes/{rid}", token=bob_token).status_code)

check("12. get recipe that does not exist", 404,
      send("GET", "/recipes/99999", token=alice_token).status_code)

r = send("PUT", f"/recipes/{rid}", {"title": "Better soup"}, alice_token)
check("13. update own recipe", 200, r.status_code, r.json().get("title") == "Better soup")

check("14. update someone else's recipe", 403,
      send("PUT", f"/recipes/{rid}", {"title": "hijack"}, bob_token).status_code)

check("15. delete someone else's recipe", 403,
      send("DELETE", f"/recipes/{rid}", token=bob_token).status_code)

check("16. delete own recipe", 200, send("DELETE", f"/recipes/{rid}", token=alice_token).status_code)

check("17. get deleted recipe", 404, send("GET", f"/recipes/{rid}", token=alice_token).status_code)

passed = 0
for name, expected, actual, ok in results:
    passed += ok
    print(f"{'PASS' if ok else 'DIFF'}  {name}: expected {expected}, got {actual}")

print(f"\n{passed}/{len(results)} pass against {BASE}")


for index, (name, expected, actual, ok) in enumerate(results, 1):
    if args.gateway and index in (11, 14, 15):
        ok = actual == 404
    if not ok:
        raise SystemExit(f"Unexpected contract result for {name}")
