"""Create the owned recipe schema in a dedicated database."""

from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(60), nullable=False, unique=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(10), nullable=False, server_default="user"),
        sa.CheckConstraint("role IN ('user','admin')", name="valid_role"),
    )
    op.create_table(
        "recipes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("instructions", sa.Text, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_recipes_user_id", "recipes", ["user_id"])


def downgrade():
    op.drop_table("recipes")
    op.drop_table("users")
