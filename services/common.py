import os
from pathlib import Path

import jwt
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env")


def require_env(name):
    value = os.getenv(name)

    if not value:
        raise RuntimeError(f"{name} is not configured")

    return value


def decode_token(auth_header, secret):
    """Returns the token payload, or None if the header or token is bad."""
    if not auth_header:
        return None

    parts = auth_header.split()

    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None

    try:
        return jwt.decode(parts[1], secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
