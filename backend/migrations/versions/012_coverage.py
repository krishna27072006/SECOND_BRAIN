"""Persist graph sampling state."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "012"
down_revision = "011"


def upgrade():
    op.add_column(
        "documents", sa.Column("graph_seen", JSONB, nullable=False, server_default="[]")
    )
    op.add_column(
        "documents",
        sa.Column("graph_enrich", sa.Boolean, nullable=False, server_default="false"),
    )
    op.execute("""UPDATE documents d SET graph_seen=s.ids FROM (
        SELECT document_id,jsonb_agg(DISTINCT chunk_id) ids FROM graph_evidence GROUP BY document_id
    ) s WHERE d.id=s.document_id""")


def downgrade():
    op.drop_column("documents", "graph_seen")
    op.drop_column("documents", "graph_enrich")
