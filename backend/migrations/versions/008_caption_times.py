"""Keep cue offsets for exact transcript citation starts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "008"
down_revision = "007"


def upgrade():
    op.add_column("document_chunks", sa.Column("cue_times", JSONB(), nullable=True))


def downgrade():
    op.drop_column("document_chunks", "cue_times")
