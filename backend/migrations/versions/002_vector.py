"""Install pgvector in this database."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade():
    # The extension may have existed before this application.
    pass
