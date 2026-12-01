from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Predictable constraint/index names, so migrations can reference them reliably.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_N_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for every model (table). Alembic discovers the models through it."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
