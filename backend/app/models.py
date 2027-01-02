from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    password_hash: Mapped[str]
    memory_enabled: Mapped[bool] = mapped_column(server_default="true")
    session_version: Mapped[int] = mapped_column(default=0)


class Workspace(Record, Base):
    __tablename__ = "workspaces"
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str]
    personal: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        Index(
            "one_personal_workspace",
            "owner_id",
            unique=True,
            postgresql_where=text("personal"),
        ),
    )


class Membership(Base):
    __tablename__ = "workspace_members"
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Document(Record, Base):
    __tablename__ = "documents"
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str]
    source_type: Mapped[str]
    content_hash: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(ARRAY(String))
    source_url: Mapped[str | None]
    source_info: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    summary: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    body: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="pending")
    error: Mapped[str | None]
    graph_seen: Mapped[list] = mapped_column(JSONB, server_default="[]")
    graph_enrich: Mapped[bool] = mapped_column(server_default="false")
    graph_status: Mapped[str] = mapped_column(server_default="idle", index=True)
    graph_error: Mapped[str | None]
    chunk_count: Mapped[int] = mapped_column(default=0)
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_workspace_document"),
        UniqueConstraint("workspace_id", "content_hash"),
        UniqueConstraint("workspace_id", "source_url", name="uq_resource_url"),
    )

    @property
    def progress(self):
        return (self.source_info or {}).get("progress")


class TranscriptRequest(Record, Base):
    __tablename__ = "transcript_requests"
    document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )


class Chunk(Record, Base):
    cue_times: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    __tablename__ = "document_chunks"
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    page: Mapped[int | None]
    seconds: Mapped[int | None]
    content: Mapped[str]
    embedding_model: Mapped[str]
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english'::regconfig, content)", persisted=True)
    )
    embedding: Mapped[list[float]] = mapped_column(Vector())
    __table_args__ = (
        UniqueConstraint("document_id", "id", name="uq_document_chunk"),
        UniqueConstraint("document_id", "position"),
        Index("ix_chunks_fts", "search_vector", postgresql_using="gin"),
    )


class Conversation(Record, Base):
    __tablename__ = "conversations"
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Message(Record, Base):
    generated_by: Mapped[str | None]
    request_id: Mapped[UUID | None] = mapped_column(unique=True)
    __tablename__ = "messages"
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    role: Mapped[str]
    content: Mapped[str]
    sources: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    suggestions: Mapped[list[str]] = mapped_column(JSONB, default=list)
    document_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), default=list)
    __table_args__ = (UniqueConstraint("conversation_id", "position"),)


class Entity(Record, Base):
    __tablename__ = "graph_entities"
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    name: Mapped[str]
    normalized: Mapped[str]
    kind: Mapped[str]
    __table_args__ = (
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("workspace_id", "normalized", "kind"),
    )


def scoped(column, table):
    return ForeignKeyConstraint(
        ["workspace_id", column],
        [table + ".workspace_id", table + ".id"],
        ondelete="CASCADE",
    )


class Relation(Record, Base):
    __tablename__ = "graph_relations"
    workspace_id: Mapped[UUID]
    source: Mapped[UUID]
    target: Mapped[UUID]
    kind: Mapped[str]
    __table_args__ = (
        scoped("source", "graph_entities"),
        scoped("target", "graph_entities"),
        CheckConstraint("source <> target"),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("workspace_id", "source", "target", "kind"),
        Index("ix_relation_target", "workspace_id", "target"),
    )


class Evidence(Record, Base):
    __tablename__ = "graph_evidence"
    workspace_id: Mapped[UUID]
    document_id: Mapped[UUID]
    chunk_id: Mapped[UUID]
    entity_id: Mapped[UUID | None]
    relation_id: Mapped[UUID | None]
    quote: Mapped[str]
    mention: Mapped[str | None]
    seconds: Mapped[int | None]
    model: Mapped[str]
    __table_args__ = (
        scoped("document_id", "documents"),
        scoped("entity_id", "graph_entities"),
        scoped("relation_id", "graph_relations"),
        ForeignKeyConstraint(
            ["document_id", "chunk_id"],
            ["document_chunks.document_id", "document_chunks.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("num_nonnulls(entity_id,relation_id)=1"),
        Index("ix_proof_doc", "document_id", "chunk_id"),
        Index("ix_proof_chunk", "workspace_id", "chunk_id"),
        Index("ix_proof_node", "workspace_id", "entity_id"),
        Index("ix_proof_link", "workspace_id", "relation_id"),
    )


class ProviderUsage(Record, Base):
    __tablename__ = "provider_usage"
    model: Mapped[str]
    units: Mapped[int]
    estimate: Mapped[int]
    attempt: Mapped[int]
    __table_args__ = (Index("usage_window", "model", "created_at"),)


class Memory(Record, Base):
    __tablename__ = "memories"
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL")
    )
    category: Mapped[str]
    origin: Mapped[str]
    content: Mapped[str]
    digest: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector())
    embedding_model: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", "digest"),)


class Insight(Record, Base):
    __tablename__ = "insights"
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    document_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid))
    fingerprint: Mapped[str]
    report: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", "fingerprint"),)
