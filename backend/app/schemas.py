from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class Registration(Credentials):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]


class Profile(BaseModel):
    id: UUID
    email: str
    name: str


class WorkspaceView(BaseModel):
    id: UUID
    name: str
    personal: bool
    created_at: datetime


Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$"
    ),
]
Tag = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[^,\x00]+$"
    ),
]
Body = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100000, pattern=r"^[^\x00]+$"
    ),
]


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title
    tags: list[Tag] = Field(default_factory=list, max_length=12)


class Note(Metadata):
    body: Body


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=2048)
    source_type: Literal["website", "youtube"] = "website"
    title: Title | None = None
    tags: list[Tag] = Field(default_factory=list, max_length=12)
    transcript: str | None = Field(
        None, min_length=1, max_length=1000000, pattern=r"^[^\x00]+$"
    )
    preferred_language: str | None = Field(
        None, pattern=r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})?$"
    )
    captions_url: str | None = Field(None, max_length=2048)


class RetryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transcript: str | None = Field(
        None, min_length=1, max_length=1000000, pattern=r"^[^\x00]+$"
    )
    preferred_language: str | None = Field(
        None, pattern=r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})?$"
    )
    captions_url: str | None = Field(None, max_length=2048)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title | None = None
    tags: list[Tag] | None = Field(None, max_length=12)
    body: Body | None = None


class Resource(Metadata):
    progress: dict | None = Field(None, exclude_if=lambda v: v is None)
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_id: UUID
    created_at: datetime
    source_type: str
    source_url: str | None = None
    status: str
    error: str | None
    chunk_count: int


class Preview(BaseModel):
    seconds: int | None = Field(None, exclude_if=lambda v: v is None)
    page: int | None
    content: str


class Detail(Resource):
    source_info: dict | None = None
    summary: dict | None = None
    body: str | None
    preview: list[Preview]


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1800, pattern=r"^[^\x00]+$"
        ),
    ]
    document_ids: list[UUID] = Field(default_factory=list, max_length=20)


class ChatRequest(SearchRequest):
    allow_groq: bool = False
    graph: bool = True
    regenerate_id: UUID | None = None
    request_id: UUID | None = None
    conversation_id: UUID | None = None


class SourceLocation(BaseModel):
    graph_added: bool = False
    source_url: str | None = None
    seconds: int | None = None
    source_type: str | None = None
    chunk_id: UUID
    document_id: UUID
    title: str
    page: int | None


class Passage(SourceLocation):
    cue_times: list | None = Field(None, exclude=True)
    content: str


class Citation(SourceLocation):
    quote: str


class Rename(BaseModel):
    title: Title


class Thread(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    updated_at: datetime


class Turn(BaseModel):
    generated_by: str | None = None
    id: UUID
    model_config = ConfigDict(from_attributes=True)
    role: str
    content: str
    sources: list[Citation]
    suggestions: list[str]
    document_ids: list[UUID]


class History(Thread):
    messages: list[Turn]
