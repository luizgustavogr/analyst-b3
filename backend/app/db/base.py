from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for every model (table). Alembic discovers the models through it."""
