# Recipe Box API

The gateway combines a user profile with that user's recipes. The original Flask application remains in `app/main.py` for contract comparisons. See the [architecture review](ARCHITECTURE_REVIEW.md) for the ownership rules and outage behavior.

## Set up and verify

From the project root on macOS or Linux, run the following with Python 3.13.

```sh
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python scripts/verify_split.py
```

The verifier starts isolated servers on temporary loopback ports with disposable secrets and empty databases. It checks the original application, the split, direct service authentication and outages. It pauses only its own recipes process and cleans up its servers on exit. No local `.env` or preexisting users are required.

Expect 17/17 baseline matches and 14/17 gateway matches. The gateway must return 404 instead of 403 on the three cross-user requests. The verifier fails on any other difference.

## Run the split manually

For a fresh checkout, create a local `.env` with two separate random values. This command refuses to overwrite an existing file. For an existing installation, check the required names in `config/example.env` and keep existing secrets private.

```sh
python - <<'PY'
import secrets
with open(".env", "x") as f:
    for key in ("JWT_SECRET", "INTERNAL_SERVICE_TOKEN"):
        print(f"{key}={secrets.token_hex(32)}", file=f)
PY
```

Run each command in a separate terminal from the project root with the virtual environment active.

```sh
python -m services.users_service    # 5001
python -m services.recipes_service  # 5002
python -m gateway.app               # 5000
```

The services initialize their own tables. The default files are `recipes.db` for users and `recipes_service.db` for recipes. Override them with `USERS_DB` and `RECIPES_DB`. The gateway uses `USERS_URL`, `RECIPES_URL` and a two-second `GATEWAY_TIMEOUT` by default.

Clients register and log in through port 5000. Use the returned bearer token for `/recipes` and `/profile`. Keep the internal service token on the server.

To run the original application instead, stop the gateway, use the default users database, then run `python -m services.users_db` and `python -m app.main`. The original app keeps recipes in memory.

For an already running disposable instance, use `python scripts/acceptance_checks.py http://127.0.0.1:5000` and append `--gateway` for the split. These direct checks create accounts in the target database. Use the isolated verifier above for routine testing.

## Render classroom demo

The free Blueprint in `render.yaml` runs three Gunicorn servers on one instance.
Only the gateway binds to Render's public port. Render generates the two secrets
as environment variables. The launcher adds a fresh session value at each start.
Use fictional data only. SQLite files on this free instance disappear on restart,
redeploy or idle spin-down. Register and log in again after a reset.

To try the launcher locally after installing requirements, use an empty test
directory for both databases and keep the virtual environment active.

```sh
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export INTERNAL_SERVICE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
demo_dir="$(mktemp -d)"
export USERS_DB="$demo_dir/users.db" RECIPES_DB="$demo_dir/recipes.db"
PORT=10000 bash scripts/start.sh
```

In a second terminal at the project root, run the following commands.

```sh
curl -i http://127.0.0.1:10000/health
venv/bin/python scripts/acceptance_checks.py http://127.0.0.1:10000 --gateway
```
