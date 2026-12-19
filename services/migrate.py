from alembic import command
from alembic.config import Config
from services.common import ROOT


def upgrade():
    config = Config()
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade()
