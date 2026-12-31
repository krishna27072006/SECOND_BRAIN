"""Opt-in saved memory records."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "013"
down_revision = "012"


def upgrade():
    op.add_column(
        "users",
        sa.Column("memory_enabled", sa.Boolean, nullable=False, server_default="true"),
    )
    op.create_table(
        "memories",
        sa.Column("id", sa.Uuid, primary_key=True),
        *(
            sa.Column(
                k,
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
            for k in ("created_at", "updated_at")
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
        sa.Column(
            "conversation_id",
            sa.Uuid,
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
        ),
        *(
            sa.Column(k, sa.String, nullable=False)
            for k in ("category", "origin", "content", "digest", "embedding_model")
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", "digest"),
    )


def downgrade():
    op.drop_table("memories")
    op.drop_column("users", "memory_enabled")
