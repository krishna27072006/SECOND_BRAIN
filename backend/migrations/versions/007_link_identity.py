"""Prevent concurrent and repeated imports of a canonical URL."""

from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.create_unique_constraint(
        "uq_resource_url", "documents", ["workspace_id", "source_url"]
    )


def downgrade():
    op.drop_constraint("uq_resource_url", "documents", type_="unique")
