from sqlmodel import SQLModel

from alembic import context
from src.config import DATA
from src.database import engine

DATA.mkdir(parents=True, exist_ok=True)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=SQLModel.metadata)
    with context.begin_transaction():
        context.run_migrations()
