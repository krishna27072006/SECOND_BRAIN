"""Source-versioned synthesis history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "014"
down_revision = "013"


def upgrade():
    op.create_table(
        "insights",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid,
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_ids", sa.ARRAY(sa.Uuid), nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
        sa.Column("report", JSONB, nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", "fingerprint"),
    )


def downgrade():
    op.drop_table("insights")
