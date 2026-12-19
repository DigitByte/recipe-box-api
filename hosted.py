"""Single-worker WSGI entry point for the hosted classroom demo."""
from gateway.app import app as application
from services.users_service import app as users
from services.recipes_service import app as recipes

application.config.update(
    LOCAL_SERVICES={"users": users, "recipes": recipes},
    MAX_CONTENT_LENGTH=128 * 1024,
)
