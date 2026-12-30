"""Reserve native transcript attempts independently of document deletion."""

import sqlalchemy as sa
from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    op.create_table(
        "transcript_requests",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "document_id", sa.Uuid, sa.ForeignKey("documents.id", ondelete="SET NULL")
        ),
    )


def downgrade():
    op.drop_table("transcript_requests")
