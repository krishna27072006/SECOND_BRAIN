"""Remote sources, transcript positions and cached summaries."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "006"
down_revision = "005"


def upgrade():
    op.add_column("documents", sa.Column("source_url", sa.String()))
    for name in ("source_info", "summary"):
        op.add_column("documents", sa.Column(name, postgresql.JSONB()))
    op.add_column("document_chunks", sa.Column("seconds", sa.Integer()))


def downgrade():
    op.drop_column("document_chunks", "seconds")
    for name in ("summary", "source_info", "source_url"):
        op.drop_column("documents", name)
