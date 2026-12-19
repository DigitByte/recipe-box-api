"""Run on macOS/Linux with isolated databases, secrets and loopback ports."""
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
SERVER = """
from importlib import import_module
import sys
from werkzeug.serving import make_server
app = import_module(sys.argv[1]).app
server = make_server('127.0.0.1', 0, app)
print(server.server_port, flush=True)
server.serve_forever()
"""


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def verify(folder):
    for package in ('services', 'gateway', 'app', 'migrations'):
        shutil.copytree(ROOT / package, folder / package, ignore=shutil.ignore_patterns('__pycache__', '*.db', '.env'))
    env = dict(os.environ, JWT_SECRET=secrets.token_hex(32),
               INTERNAL_SERVICE_TOKEN=secrets.token_hex(32),
               USERS_DB=str(folder / 'recipes.db'), RECIPES_DB=str(folder / 'split.db'),
               NO_PROXY='127.0.0.1', no_proxy='127.0.0.1', PYTHON_DOTENV_DISABLED='1')
    for name in ('GATEWAY_TIMEOUT', 'PYTHONPATH', 'POSTGRES_HOST'):
        env.pop(name, None)
    processes = []

    def start(module):
        proc = subprocess.Popen([sys.executable, '-c', SERVER, module], cwd=folder,
                                env=env, stdout=subprocess.PIPE, text=True)
        processes.append(proc)
        port = int(proc.stdout.readline())
        return proc, f'http://127.0.0.1:{port}'

    def contract(url, *options):
        subprocess.run([sys.executable, ROOT / 'scripts/acceptance_checks.py', url, *options],
                       cwd=folder, env=env, check=True)

    client = requests.Session()
    client.trust_env = False

    def check(url, status, headers=None, body=None):
        start_time = time.monotonic()
        r = client.request('GET' if body is None else 'POST', url, headers=headers,
                           json=body, timeout=6)
        elapsed = time.monotonic() - start_time
        print(f'{r.request.method} {r.request.path_url} {r.status_code} {elapsed:.3f}s')
        assert r.status_code == status
        return r.json()

    try:
        subprocess.run([sys.executable, '-m', 'services.users_db'], cwd=folder, env=env, check=True)
        old, base = start('app.main')
        contract(base)
        stop(old)
        # Start the split with no prior schema or data.
        env['RECIPE_BOX_DB'] = str(folder / 'recipe_box.db')
        subprocess.run([sys.executable, '-m', 'services.migrate'], cwd=folder, env=env, check=True)
        users, env['USERS_URL'] = start('services.users_service')
        recipes, env['RECIPES_URL'] = start('services.recipes_service')
        _, base = start('gateway.app')
        contract(base, '--gateway')
        account = dict(username='demo', email='demo@example.com', password=secrets.token_hex(16))
        user = check(base + '/register', 201, body=account)
        token = check(base + '/login', 200, body=account)['token']
        auth = {'Authorization': 'Bearer ' + token}
        service = {'X-Internal-Service-Token': env['INTERNAL_SERVICE_TOKEN']}
        direct = env['RECIPES_URL'] + '/recipes'
        check(direct, 403, auth)
        check(direct, 403, {**auth, 'X-Internal-Service-Token': 'wrong'})
        check(direct, 401, service)
        check(direct, 401, {**service, 'Authorization': 'Bearer invalid'})
        assert check(direct, 200, {**service, **auth}) == []
        item = check(base + '/recipes', 201, auth, dict(title='Soup', instructions='Simmer.'))
        profile = base + '/profile'
        assert check(profile, 200, auth) == dict(user=user, recipes=[item], partial=False, missing=[])
        partial = dict(user=user, recipes=None, partial=True, missing=['recipes'])
        print('Recipes frozen')
        recipes.send_signal(signal.SIGSTOP)
        try:
            assert check(profile, 200, auth) == partial
            assert check(base + '/recipes', 504, auth) == {'error': 'recipes service timed out'}
        finally:
            recipes.send_signal(signal.SIGCONT)
        stop(recipes)
        print('Recipes stopped')
        assert check(profile, 200, auth) == partial
        assert check(base + '/recipes', 503, auth) == {'error': 'recipes service unavailable'}
        check(base + '/login', 200, body=account)
        stop(users)
        print('Users stopped')
        check(profile, 503, auth)
    finally:
        for proc in reversed(processes):
            stop(proc)
        client.close()


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization to enable assertions.')
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
    print('All expected contracts and outage checks passed.')
