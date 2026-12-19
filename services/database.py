"""Shared relational storage for users and their recipes."""

import os
from flask import g
from sqlalchemy import ForeignKey, String, Text, URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from services.common import ROOT, require_env


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(10), default="user")
    recipes: Mapped[list["Recipe"]] = relationship(back_populates="owner")


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    instructions: Mapped[str] = mapped_column(Text)
    owner: Mapped[User] = relationship(back_populates="recipes")

    def public(self):
        return dict(
            id=self.id,
            title=self.title,
            instructions=self.instructions,
            user_id=str(self.user_id),
            username=self.owner.username,
        )


def database_url():
    if os.getenv("POSTGRES_HOST"):
        return URL.create(
            "postgresql+psycopg",
            username="recipebox",
            password=require_env("POSTGRES_PASSWORD"),
            host=os.environ["POSTGRES_HOST"],
            database="recipebox",
        )
    return URL.create(
        "sqlite", database=os.getenv("RECIPE_BOX_DB", str(ROOT / "recipe_box.db"))
    )


engine = create_engine(database_url(), pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")


def db():
    if "session" not in g:
        g.session = Session(engine)
    return g.session


def close_session(error=None):
    session = g.pop("session", None)
    if session is not None:
        session.close()
