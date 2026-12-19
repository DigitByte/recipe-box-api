"""Generate local configuration without overwriting existing credentials."""

import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
path = root / ".env"
if path.exists():
    raise SystemExit(
        ".env already exists. Keep your keys and add any missing names from .env.example."
    )
with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
    for line in (root / ".env.example").read_text().splitlines():
        key, value = line.split("=", 1)
        print(f"{key}={value or secrets.token_hex(32)}", file=out)
