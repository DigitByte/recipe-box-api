# Architecture Review Ticket: recipe-box-api service split

Checklist: three ports (5000 gateway, 5001 users, 5002 recipes), two checks on the recipes service, one 2 second timeout, partial response marked with `"partial": true` and `"missing": ["recipes"]`.

> Historical snapshot of the original service split. For the current shared relational schema, migration and Compose setup, see the [README](README.md).

## (1) Ownership table

| Piece | Owner | Port |
|---|---|---|
| Users: register, login, issuing the JWT, the users table | Users service | 5001 |
| Recipes: create, list, get, update, delete, the recipes table (its own database file) | Recipes service | 5002 |
| Public entry point, routing, adding the internal token on recipe calls, the 2 second timeout, the composed `/profile` response | Gateway | 5000 |

The relationship-based check I retired is `ensure_owner` in the old app. It loaded a recipe and compared its `user_id` to the logged in user, and it answered 403 when they did not match. The old app read the recipe from its in-memory list and the user ID from the JWT. It did not need a users-table join.

What replaced it: the recipes service never looks up a user. It reads the user id from the `sub` claim in the JWT, and the list filters on `user_id`, and individual reads, updates and deletes include `WHERE id = ? AND user_id = ?`. A recipe that is not yours is simply not found, so it answers 404.

The JWT secret is shared on purpose. The users service signs tokens with it and the recipes service verifies them with it.

## (2) Trust boundaries

The recipes service runs two checks on every request, in this order.

1. Internal service token. The caller must send the `X-Internal-Service-Token` header with the value of `INTERNAL_SERVICE_TOKEN`. Missing or wrong: **403**.
2. User JWT. The caller must send `Authorization: Bearer <token>` signed with the shared secret. Missing, malformed, bad signature or expired: **401**.

I check the service token first, so a client that goes around the gateway is turned away before the service looks at anything else.

Proof, run against port 5002 directly:

```bash
# no internal token: 403
curl -i http://127.0.0.1:5002/recipes -H "Authorization: Bearer $TOKEN"
```
```
HTTP/1.1 403 FORBIDDEN
{"error":"Forbidden"}
```

```bash
# wrong internal token: 403
curl -i http://127.0.0.1:5002/recipes -H "X-Internal-Service-Token: wrong" -H "Authorization: Bearer $TOKEN"
```
```
HTTP/1.1 403 FORBIDDEN
{"error":"Forbidden"}
```

```bash
# right internal token, bad JWT: 401
curl -i http://127.0.0.1:5002/recipes -H "X-Internal-Service-Token: $INTERNAL_SERVICE_TOKEN" -H "Authorization: Bearer not.a.real.token"
```
```
HTTP/1.1 401 UNAUTHORIZED
{"error":"Invalid or missing token"}
```

```bash
# right internal token, no JWT: 401
curl -i http://127.0.0.1:5002/recipes -H "X-Internal-Service-Token: $INTERNAL_SERVICE_TOKEN"
```
```
HTTP/1.1 401 UNAUTHORIZED
{"error":"Invalid or missing token"}
```

With both right, the same call returns 200 and the recipe list. The header is `X-Internal-Service-Token` and not the bare variable name, because Flask's dev server drops headers that contain underscores.

## (3) Degraded evidence

I chose a **2 second** timeout. These are local calls that finish in a few milliseconds, so 2 seconds is plenty for a healthy service and short enough that a hung one does not stall the client.

All services running:

```bash
curl -s http://127.0.0.1:5000/profile -H "Authorization: Bearer $TOKEN"
```
```json
{
  "missing": [],
  "partial": false,
  "recipes": [
    {"id": 1, "instructions": "Simmer tomatoes for 20 minutes.", "title": "Tomato soup", "user_id": "5", "username": "demo"},
    {"id": 2, "instructions": "Mix, rest, fry.", "title": "Pancakes", "user_id": "5", "username": "demo"}
  ],
  "user": {"email": "demo@example.com", "id": 5, "username": "demo"}
}
```
Status 200 in 0.003s.

Same request with the recipes service stopped:

```json
{
  "missing": ["recipes"],
  "partial": true,
  "recipes": null,
  "user": {"email": "demo@example.com", "id": 5, "username": "demo"}
}
```
Status 200 in 0.008s. The connection is refused right away, so the timeout is not reached.

The partial response marks the missing piece two ways: `"partial": true` and `"missing": ["recipes"]`, with `recipes` set to `null` so it cannot be mistaken for an empty list.

I also froze the recipes service with `kill -STOP` so it accepts the connection but never answers. The gateway gave up at the timeout:

| Request | Result | Time |
|---|---|---|
| `GET /profile`, recipes frozen | 200, same partial response | 2.016s |
| `GET /recipes`, recipes frozen | 504 `{"error":"recipes service timed out"}` | 2.009s |
| `GET /recipes`, recipes stopped | 503 `{"error":"recipes service unavailable"}` | 0.002s |
| `POST /login`, recipes stopped | 200 | n/a |

Users and login keep working. If the users service is down, `/profile` returns 503 or 504 as a whole, because without the user there is nothing to build the response around.

## (4) Contract check

I reconstructed 17 acceptance checks from the local single app (register, login, create, list, get, update and delete, with the 400, 401, 403 and 404 cases). `scripts/acceptance_checks.py` runs the same list against any base URL.

- Old single app on port 5000: 17/17 pass.
- Gateway on port 5000: **14/17 pass**.

The 3 that differ are intentional:

| Check | Old app | Gateway |
|---|---|---|
| 11. get someone else's recipe | 403 | 404 |
| 14. update someone else's recipe | 403 | 404 |
| 15. delete someone else's recipe | 403 | 404 |

The recipes service now scopes every query by the user id in the token, so another person's recipe is indistinguishable from one that does not exist. The status code alone no longer tells a caller whether another user owns that ID.

New behavior that was not on the list: `GET /profile`, plus 503 and 504 answers when a service is down.

### Isolated rerun

Run `python scripts/verify_split.py` on macOS or Linux. This repeat uses temporary ports, new databases and generated credentials. The JSON examples above come from the earlier manual run. The repeat checked the full and partial response fields with a new user and one recipe.

| Recipes state | GET /profile | GET /recipes |
|---|---|---|
| Frozen | 200 partial in 2.004s | 504 in 2.005s |
| Stopped | 200 partial in 0.007s | 503 in 0.002s |

Login still returned 200 with recipes stopped. With users also stopped, the profile returned 503.

## (5) Next frontier

Cross-service logging. Right now each service writes its own log and I cannot follow one request across three terminals. It would attach at the gateway: generate a request ID once per incoming request in a gateway `before_request` hook, reuse it in both calls from `gateway/app.py`, send it as an `X-Request-ID` header, and have each service log it from a `before_request` hook. One id would then tie a gateway line to the users line and the recipes line.
