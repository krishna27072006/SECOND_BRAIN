"""Remember one client-generated request ID per completed exchange."""

import sqlalchemy as sa
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.add_column("messages", sa.Column("request_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_messages_request_id", "messages", ["request_id"])


def downgrade():
    op.drop_constraint("uq_messages_request_id", "messages", type_="unique")
    op.drop_column("messages", "request_id")
