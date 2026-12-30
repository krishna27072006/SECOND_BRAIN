"""Evidence-backed graph with workspace-scoped keys."""

import sqlalchemy as sa
from alembic import op

revision = "010"
down_revision = "009"


def base():
    return [
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("workspace_id", sa.Uuid, nullable=False),
    ]


def scoped(key, table):
    return sa.ForeignKeyConstraint(
        ["workspace_id", key],
        [table + ".workspace_id", table + ".id"],
        ondelete="CASCADE",
    )


def upgrade():
    op.add_column(
        "documents",
        sa.Column("graph_status", sa.String, server_default="idle", nullable=False),
    )
    op.add_column("documents", sa.Column("graph_error", sa.String))
    op.create_index("ix_documents_graph_status", "documents", ["graph_status"])
    op.create_unique_constraint(
        "uq_workspace_document", "documents", ["workspace_id", "id"]
    )
    op.create_unique_constraint(
        "uq_document_chunk", "document_chunks", ["document_id", "id"]
    )
    op.create_table(
        "graph_entities",
        *base(),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("normalized", sa.String, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("workspace_id", "id"),
        sa.UniqueConstraint("workspace_id", "normalized", "kind"),
    )
    op.create_table(
        "graph_relations",
        *base(),
        sa.Column("source", sa.Uuid, nullable=False),
        sa.Column("target", sa.Uuid, nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        scoped("source", "graph_entities"),
        scoped("target", "graph_entities"),
        sa.CheckConstraint("source <> target"),
        sa.UniqueConstraint("workspace_id", "id"),
        sa.UniqueConstraint("workspace_id", "source", "target", "kind"),
    )
    op.create_index("ix_relation_target", "graph_relations", ["workspace_id", "target"])
    op.create_table(
        "graph_evidence",
        *base(),
        sa.Column("document_id", sa.Uuid, nullable=False),
        sa.Column("chunk_id", sa.Uuid, nullable=False),
        sa.Column("entity_id", sa.Uuid),
        sa.Column("relation_id", sa.Uuid),
        sa.Column("quote", sa.String, nullable=False),
        sa.Column("mention", sa.String),
        sa.Column("seconds", sa.Integer),
        sa.Column("model", sa.String, nullable=False),
        scoped("document_id", "documents"),
        scoped("entity_id", "graph_entities"),
        scoped("relation_id", "graph_relations"),
        sa.ForeignKeyConstraint(
            ["document_id", "chunk_id"],
            ["document_chunks.document_id", "document_chunks.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("num_nonnulls(entity_id,relation_id)=1"),
    )
    for name, cols in {
        "doc": ["document_id", "chunk_id"],
        "chunk": ["workspace_id", "chunk_id"],
        "node": ["workspace_id", "entity_id"],
        "link": ["workspace_id", "relation_id"],
    }.items():
        op.create_index("ix_proof_" + name, "graph_evidence", cols)


def downgrade():
    for name in ("graph_evidence", "graph_relations", "graph_entities"):
        op.drop_table(name)
    op.drop_constraint("uq_document_chunk", "document_chunks")
    op.drop_constraint("uq_workspace_document", "documents")
    op.drop_index("ix_documents_graph_status", table_name="documents")
    op.drop_column("documents", "graph_status")
    op.drop_column("documents", "graph_error")
