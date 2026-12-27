"""Record source modification time at queue insertion."""

import sqlalchemy as sa

from alembic import op

revision = "3bc691d676da"
down_revision = "1623d84dc520"


def upgrade() -> None:
    # Older rows have no trustworthy observation of the original file.
    op.add_column("tasks", sa.Column("mtime_ns", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("tasks", "mtime_ns")
