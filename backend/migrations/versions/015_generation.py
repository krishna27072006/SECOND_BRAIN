"""Optional per-turn generation provenance."""

import sqlalchemy as sa
from alembic import op

revision = "015"
down_revision = "014"


def upgrade():
    op.add_column("messages", sa.Column("generated_by", sa.String(), nullable=True))


def downgrade():
    op.drop_column("messages", "generated_by")
