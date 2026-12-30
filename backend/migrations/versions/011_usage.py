"""Content-free rolling Gemini reservations."""

import sqlalchemy as sa
from alembic import op

revision = "011"
down_revision = "010"


def upgrade():
    op.create_table(
        "provider_usage",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("model", sa.String, nullable=False),
        *(
            sa.Column(name, sa.Integer, nullable=False)
            for name in ("units", "estimate", "attempt")
        ),
    )
    op.create_index("usage_window", "provider_usage", ["model", "created_at"])


def downgrade():
    op.drop_table("provider_usage")
