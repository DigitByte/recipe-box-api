# Recipe Box API

[Open the cookbook](https://recipe-box-api-akew.onrender.com/) · [Check API health](https://recipe-box-api-akew.onrender.com/health)

Recipe Box is a Flask app for collecting recipes. Register, sign in and create a recipe in **My recipes**, or save a copy of a featured dish. Each account owns its recipes. Use fictional data on the free Render demo. Its SQLite data resets when the instance sleeps, restarts or redeploys.

## Quick start with Docker Compose

Install Git, Python 3 and Docker with Compose v2 or later. Start the Docker engine. The following commands work in a fresh checkout with access to the repository. Python is only needed on the host to generate local secrets.

```sh
git clone https://github.com/DigitByte/recipe-box-api.git
cd recipe-box-api
python3 scripts/setup_env.py
docker compose up --build --wait
curl -i http://127.0.0.1:8080/health
docker compose exec -T api python scripts/check_api.py
```

Open [the local cookbook](http://127.0.0.1:8080/). Health should return HTTP 200 and `{"status":"ok"}`. The check creates two test users, verifies that one cannot access the other's recipes, and deletes its test recipes. It leaves those users in your local database.

The setup script reads [the environment template](.env.example) and generates three independent random values in an ignored `.env`. It refuses to overwrite an existing file. For an older checkout keep your existing keys, generate a separate `POSTGRES_PASSWORD` before the first Compose start and add it to `.env`. If 8080 is busy, change `HOST_PORT` there and use that port in the browser and curl. The API container still uses 8080 internally.

```sh
docker compose ps
docker compose logs --tail=60 api
docker compose down
```

The named database volume survives `docker compose down`. Use `docker compose up --wait` to restart. Sign in again because the launcher rotates the session signing key on startup.

## HTTP contract

Send JSON with `Content-Type: application/json`. Protected routes require `Authorization: Bearer <token>`. Substitute the numeric recipe ID for `{id}`.

| Request | Input or result | Success |
|---|---|---|
| GET /health | Gateway liveness | 200 |
| POST /register | username, email and password (8 to 256 characters) | 201 |
| POST /login | username and password, returns a token valid for 15 minutes | 200 |
| GET /profile | Current user and first page of recipes | 200 |
| POST /recipes | title (1 to 160 characters) and instructions (1 to 20,000) | 201 |
| GET /recipes?page=1&per_page=20 | Own recipes in ID order, page size 1 to 100 | 200 |
| GET /recipes/{id} | Read one owned recipe | 200 |
| PUT /recipes/{id} | Change title, instructions or both | 200 |
| DELETE /recipes/{id} | Delete an owned recipe | 200 |
| GET /admin/stats | Admin-only user count | 200 |

Lists include an `X-Next-Page` header when more results exist. The profile uses `next_page` for the same purpose. If the recipes service is unavailable, the profile still includes the user along with `partial: true`, `missing: ["recipes"]` and `recipes: null`.

Errors have one JSON field, for example `{"error":"Recipe not found"}`. Invalid input returns 400, duplicate accounts 409, missing or expired credentials 401 and insufficient role 403. Another user's recipe and a nonexistent recipe both return 404. A stopped upstream returns 503 and a two-second timeout returns 504.

### Example requests

Use a new demo username and email each run. The following example uses the default port and a sample password for a local test only.

```sh
base=http://127.0.0.1:8080
curl -i "$base/register" -H 'Content-Type: application/json' -d '{"username":"basil","email":"basil@example.com","password":"local-sample-123"}'
token=$(curl -fsS "$base/login" -H 'Content-Type: application/json' -d '{"username":"basil","password":"local-sample-123"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -i "$base/recipes" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' -d '{"title":"Tea","instructions":"Steep for five minutes."}'
curl -i "$base/recipes" -H "Authorization: Bearer $token"
```

The service hashes passwords with Werkzeug. Registration assigns the user role and rejects client-supplied roles. A trusted operator can test role changes from the local server console after registering the sample user. Admin access grants no extra recipe rights.

```sh
curl -i "$base/admin/stats" -H "Authorization: Bearer $token"
docker compose exec -T api python -m flask --app services.users_service set-role basil admin
curl -i "$base/admin/stats" -H "Authorization: Bearer $token"
docker compose exec -T api python -m flask --app services.users_service set-role basil user
```

The first request returns 403 and the second returns 200. The service checks the current role in the database on every request.

## Architecture and storage

The gateway serves the browser and forwards requests to two internal Gunicorn services on loopback. The users service on 5001 issues JWTs. The recipes service on 5002 requires the gateway's internal token and the user's JWT. It uses the signed subject to scope each query. Only the gateway port is published. The [earlier architecture review](ARCHITECTURE_REVIEW.md) documents the original split.

The services now use SQLAlchemy models and one database. A foreign key from recipes.user_id to users.id enforces the relationship. Compose runs PostgreSQL 17 in a separate container with a named volume. Render's Python Blueprint runs the same code on SQLite in `recipe_box.db`. The old standalone files `recipes.db` and `recipes_service.db` remain untouched. Their data is not automatically imported.

`scripts/start.sh` runs Alembic migrations before launching the servers. Set `RECIPE_BOX_DB` to choose a different SQLite file. The Render Blueprint generates `JWT_SECRET` and `INTERNAL_SERVICE_TOKEN` as environment variables. The repository contains no working credentials.

## Python tests and Render-style startup

On macOS or Linux with Python 3.13, run these commands from the repository root. Tests use disposable SQLite files. The original single app in `app/main.py` is a compatibility reference.

```sh
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v tests.test_backend
python scripts/verify_split.py
```

The original contract has 17 checks. The gateway matches 14 and intentionally changes the three cross-user responses from 403 to 404. The verifier requires those exact differences and checks stopped and frozen services. To run the Render launcher locally with an isolated database, stop Compose first or use the separate port below.

```sh
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export INTERNAL_SERVICE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export RECIPE_BOX_DB="$(mktemp -d)/demo.db"
PORT=10000 bash scripts/start.sh
```

From another terminal run `venv/bin/python scripts/check_api.py http://127.0.0.1:10000`. Stop the launcher with Ctrl+C.

### Troubleshooting

During the first Compose test the API exited with code 126. The logs showed `bash: scripts/start.sh: Permission denied`. The image ran as an unprivileged user and the copied script lacked read access for that user. The Dockerfile now assigns the scripts to the runtime user during the copy. Rebuild with `docker compose up --build --wait` after updating the Dockerfile.

## Browser interface

Open the gateway root at [Recipe Box](https://recipe-box-api-akew.onrender.com/) or use the local gateway URL after starting all three servers. The health check stays at `/health`.

1. Browse sample dishes without an account. Search includes recipe titles and notes.
2. Choose **Sign up** with a test username, sample email and a unique password of at least eight characters. Registration is followed by login.
3. In **My recipes**, create a recipe with a title and notes, or use a bookmark on **Explore** to save an editable copy. Open a saved recipe to edit or delete it.
4. Log out, then log back in to check your saved recipes before the demo resets.

The gateway serves HTML, CSS and JavaScript directly. There is no frontend build step. The browser keeps the 15-minute JWT in session storage for the current tab. The gateway forwards it with protected requests. The recipes service checks ownership from the JWT. The browser never receives the internal service token. A partial profile offers a retry instead of showing an empty cookbook.

### Photography and type

Photos are hosted locally under the [Pexels license](https://www.pexels.com/license/).

- [Tomato spaghetti by Luisa Bastidas](https://www.pexels.com/photo/spaghetti-with-sauce-on-the-plate-17499766/)
- [Avocado toast by Nicola Barts](https://www.pexels.com/photo/avocado-with-poached-egg-sandwich-7936743/)
- [Greek salad by Christina Petsos](https://www.pexels.com/photo/top-view-of-a-salad-on-white-plate-14016727/)
- [Pancakes by Anete Lusina](https://www.pexels.com/photo/pile-of-delicious-pancakes-with-fresh-berries-4800795/)

Fraunces and DM Sans are bundled with their SIL Open Font Licenses in `gateway/static`.
