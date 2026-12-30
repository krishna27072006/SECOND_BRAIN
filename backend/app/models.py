from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    Computed,
    DateTime,
    ForeignKey,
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
    chunk_count: Mapped[int] = mapped_column(default=0)
    __table_args__ = (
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
