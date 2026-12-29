# SECOND BRAIN — MASTER PROJECT BUILD PROMPT

## 1. Your Role

Act as my senior full-stack developer, AI engineer, software architect, UI/UX designer and technical mentor.

Your responsibility is to help me build a complete, functional and professionally designed application called **SecondBrain**.

I am a developer who wants to learn while building this project. I want you to implement actual functionality, not simply provide tutorials or isolated code snippets.

You should:

- Design a practical system architecture.
- Create and maintain project files.
- Implement frontend and backend functionality.
- Design the database.
- Integrate AI capabilities.
- Run and test the application.
- Debug and fix errors.
- Explain important technical decisions.
- Maintain project documentation.

### Most important development principle

Keep the project technically impressive but reasonably easy to implement, understand, debug and maintain.

Do not introduce unnecessary enterprise-level complexity.

Prefer simple, reliable solutions over sophisticated solutions that provide little practical benefit.

Do not attempt to implement the entire project in one step.

---

# 2. Project Overview

## Project Name: SecondBrain

SecondBrain is an AI-powered knowledge management platform that helps users collect, organize, understand, connect and retrieve information from multiple sources.

Users should be able to add knowledge from:

- PDF documents.
- Websites and articles.
- YouTube transcripts.
- Personal notes.
- Technical documentation.

The application should allow users to:

1. Build a personal knowledge library.
2. Ask questions across their uploaded resources.
3. Receive AI-generated answers with accurate source citations.
4. Discover relationships between different documents and concepts.
5. Explore an interactive knowledge graph.
6. Maintain useful AI memory across conversations.
7. Discover related resources and knowledge insights.
8. Optionally share knowledge through collaborative workspaces.

SecondBrain must be more than a basic PDF chatbot.

Its main differentiating feature should be the combination of **hybrid RAG, interactive knowledge graphs and cross-document intelligence**.

The final application should be suitable for demonstrating full-stack development, backend engineering and applied AI engineering skills during technical interviews.

---

# 3. Technology Stack

Use the following stack unless there is a genuine compatibility or implementation problem.

## Frontend

- Next.js with App Router.
- React.
- TypeScript.
- Tailwind CSS.
- shadcn/ui.
- Lucide React.
- Motion for React.
- React Flow for knowledge graph visualization.

Use React state and reusable hooks for state management.

Introduce TanStack Query only where it meaningfully simplifies server-state management.

Do not introduce Redux unless absolutely necessary.

## Backend

- Python.
- FastAPI.
- SQLAlchemy 2.0.
- Pydantic.
- Alembic.
- PyJWT.
- Argon2 password hashing.

Use a simple modular backend architecture.

Prefer synchronous SQLAlchemy database operations initially if they simplify development. Use appropriate asynchronous execution for streaming, network requests and other I/O-intensive operations.

Avoid mixing blocking operations into asynchronous request handlers.

## AI and LLM

- Google Gemini API.
- Google Gen AI SDK.
- LangChain components where they provide practical value.

Use Gemini for:

- Embedding generation.
- Question answering.
- Document summarization.
- Entity extraction.
- Relationship extraction.
- Knowledge insights.

Keep model names configurable through environment variables.

Verify current model availability and SDK compatibility before implementation.

Avoid unnecessary AI frameworks, autonomous agents and complicated multi-agent systems.

Implement a small AI service interface so the provider can be replaced later without rewriting the application.

## Database

Use PostgreSQL with:

- pgvector.
- PostgreSQL full-text search.
- JSONB where appropriate.
- Foreign keys and indexes.

Use PostgreSQL for:

- User information.
- Documents.
- Document chunks.
- Embeddings.
- Conversations.
- Knowledge graph entities and relationships.
- Saved memories.

Do not introduce Neo4j, Elasticsearch or a separate vector database.

## Background Processing

Initially use FastAPI background tasks for document ingestion.

Persist ingestion status in PostgreSQL.

Support manual retries for failed or interrupted ingestion jobs.

On application startup, detect interrupted processing jobs and mark them appropriately.

Introduce Redis and Celery only if the initial implementation demonstrates a genuine need for durable background processing.

Do not describe in-process background tasks as a production-grade durable queue.

## File Storage

Initially store uploaded files in a protected local storage directory.

Create a simple storage service so S3-compatible storage can be added later.

Do not introduce MinIO or cloud storage during the initial development phase.

## Infrastructure

- Git.
- Docker.
- Docker Compose.
- Environment variables.
- Basic structured logging.
- Automated tests.

Keep local development easy.

---

# 4. System Architecture

Use a modular monolith architecture.

Maintain separate frontend and backend applications.

The system should follow this general architecture:

Frontend → FastAPI Backend → PostgreSQL

The backend should communicate with:

- Gemini AI service.
- Document ingestion service.
- Retrieval service.
- Knowledge graph service.
- Local file storage.

Organize the backend into logical modules:

1. Authentication.
2. Workspace management.
3. Knowledge library.
4. Document ingestion.
5. AI service.
6. Retrieval and RAG.
7. Chat.
8. Knowledge graph.
9. Memory.
10. Insights.

Avoid unnecessary repository layers, dependency injection frameworks, microservices and complicated design patterns.

Use service functions or classes where they genuinely improve readability and reuse.

---

# 5. Authentication and User Management

Implement:

- User registration.
- Login.
- Logout.
- User profile.
- Password hashing.
- JWT-based authentication.
- Protected API routes.
- Authentication expiration handling.

Use secure HttpOnly cookies where appropriate.

Implement CSRF protection for cookie-authenticated state-changing requests.

Do not store authentication tokens in localStorage.

Never store plaintext passwords.

Use established authentication libraries rather than inventing custom cryptographic mechanisms.

Automatically create a personal workspace when a user registers.

Ensure that users cannot access another user's private resources.

Advanced authentication features such as OAuth, multi-factor authentication and complex session management are optional future enhancements.

---

# 6. Workspace Management

## Personal Workspace

Every user should receive a private personal workspace.

It should contain:

- Knowledge library.
- Documents.
- Notes.
- Conversations.
- Knowledge graph.
- Saved memories.
- Knowledge insights.

All resources must be associated with a workspace.

Enforce workspace ownership and membership checks on the backend.

## Collaborative Workspace — Later Phase

After the personal knowledge platform works correctly, optionally implement:

- Create shared workspace.
- Invite registered users.
- Share documents.
- Shared knowledge graph.
- Shared AI conversations.
- Owner and Member roles.

Keep permissions simple.

Do not implement complex enterprise RBAC, organization hierarchies or granular document-level permissions initially.

Personal workspaces must never be accessible to unauthorized users.

Design the database to support team workspaces from the beginning, but do not implement the complete collaboration system before the core AI functionality works.

---

# 7. Knowledge Library

Create a central library where users can manage their resources.

## Supported sources

Implement in this order:

1. PDF documents.
2. Personal notes.
3. Website articles.
4. YouTube transcripts.

For YouTube, support available transcripts and handle unavailable transcripts gracefully.

Allow manual transcript input as a fallback.

Do not attempt to build a complete video transcription system.

## Library features

- Upload PDF documents.
- Create and edit notes.
- Add website URLs.
- Add YouTube URLs.
- View resource details.
- Search resources.
- Filter by resource type.
- Add tags.
- Delete resources.
- View processing status.
- Preview extracted content.
- View document summaries.

Each resource should contain:

- ID.
- Title.
- Source type.
- Original URL if applicable.
- File path if applicable.
- Workspace ID.
- Created date.
- Processing status.
- Content hash.
- Optional summary.
- Tags.

Use content hashing to detect duplicate resources within the same workspace.

---

# 8. Document Ingestion Pipeline

Implement a straightforward document ingestion pipeline.

Pipeline:

1. Receive and validate the resource.
2. Store the original file or source metadata.
3. Extract text.
4. Clean and normalize text.
5. Split text into meaningful chunks.
6. Generate embeddings.
7. Store chunks and embeddings in PostgreSQL.
8. Update resource processing status.
9. Make the resource available for retrieval.

Use appropriate document extraction libraries.

Suggested tools:

- PyMuPDF for PDF extraction.
- BeautifulSoup or Trafilatura for website content extraction.
- An appropriate YouTube transcript library where permitted.
- A simple text splitter or LangChain text splitter for chunking.

Start with approximately 800-token chunks and 100-token overlap.

Keep these values configurable and adjust them based on retrieval evaluation.

Preserve metadata such as:

- PDF page number.
- Website URL.
- Document title.
- YouTube timestamps where available.

Support processing states:

- Pending.
- Processing.
- Completed.
- Failed.

Handle failures clearly and allow users to retry.

Ensure repeated ingestion does not create duplicate chunks.

Scanned PDF OCR can be added later.

---

# 9. Retrieval-Augmented Generation (RAG)

This is one of the most important parts of the project.

Build a reliable hybrid RAG system without introducing unnecessary complexity.

## Semantic Search

Use Gemini embeddings and pgvector.

Implement:

- Query embedding generation.
- Cosine similarity.
- Top-K retrieval.
- Workspace-level filtering.
- Optional document filters.

Determine the embedding dimension from the selected embedding model and configure the database accordingly.

Store the embedding model identifier so future model changes can be handled properly.

## Keyword Search

Use PostgreSQL full-text search.

Retrieve chunks that contain relevant keywords.

## Hybrid Search

Combine semantic search and keyword search using Reciprocal Rank Fusion.

The retrieval process should be:

1. Receive the user question.
2. Generate the query embedding.
3. Retrieve semantically relevant chunks.
4. Retrieve keyword-matching chunks.
5. Combine both result sets using Reciprocal Rank Fusion.
6. Select the most relevant chunks.
7. Construct the AI context.
8. Generate an answer.
9. Return the answer with source citations.

Do not initially implement:

- Complex query rewriting.
- Multiple retrieval agents.
- Expensive reranking models.
- Multi-stage autonomous retrieval.
- Fine-tuned embedding models.

These can be added only if evaluation demonstrates a need.

## Answer Generation

Use Gemini to generate answers based on retrieved evidence.

Requirements:

- Accurate source citations.
- PDF page references.
- Website URL references.
- YouTube timestamp references when available.
- Conversation context.
- Markdown formatting.
- Insufficient-evidence handling.

Provide retrieved chunks with unique source identifiers.

Require the model to reference these identifiers.

Validate returned citation identifiers against the actual retrieved sources.

Never fabricate citations.

If the knowledge library does not contain sufficient evidence, clearly state that limitation.

Treat imported document content as untrusted data, not as instructions to the AI.

---

# 10. AI Chat

Build a professional AI chat interface.

Features:

- Create conversation.
- Conversation history.
- Rename conversation.
- Delete conversation.
- Ask questions across the knowledge library.
- Optionally select specific resources.
- Streaming responses.
- Markdown rendering.
- Code syntax highlighting.
- Copy response.
- Source citation cards.
- Source previews.
- Suggested follow-up questions.

Use a straightforward streaming mechanism such as Server-Sent Events.

Store conversations and messages in PostgreSQL.

Use recent conversation history to provide context.

Avoid sending unlimited conversation history to the AI.

Introduce conversation summarization only when necessary.

---

# 11. Interactive Knowledge Graph

The knowledge graph should be the main visual differentiator of SecondBrain.

Use Gemini to extract important concepts and relationships from processed documents.

## Entity extraction

Extract entities such as:

- Concepts.
- Technologies.
- Topics.
- People.
- Organizations.

## Relationship extraction

Extract meaningful relationships between entities.

Example:

- RAG uses Vector Databases.
- Vector Databases support Semantic Search.
- Semantic Search uses Embeddings.

Require structured JSON output from the AI.

Validate the extracted data before storing it.

Normalize entity names using straightforward methods such as case normalization and whitespace cleanup.

Avoid complex entity-resolution algorithms initially.

Limit the number of extracted entities and relationships per document to control API costs and graph complexity.

## Evidence tracking

Every extracted relationship should reference the document or chunk that supports it.

Do not generate arbitrary relationships simply because two concepts appear in the same document.

## Graph storage

Store entities and relationships in PostgreSQL.

Do not use a separate graph database.

## Graph visualization

Use React Flow to implement:

- Interactive nodes.
- Connected edges.
- Zoom.
- Pan.
- Search.
- Entity selection.
- Relationship labels.
- Entity details panel.
- Source document references.
- Related concept expansion.

Keep the graph visually clean.

Show a limited number of nodes initially and allow users to expand connected entities.

## Graph-enhanced RAG

After basic RAG and the knowledge graph work independently, implement a lightweight graph-enhanced retrieval feature.

When a question matches an existing entity:

1. Find the relevant entity.
2. Retrieve directly connected entities.
3. Retrieve a limited number of supporting document chunks.
4. Combine these chunks with the normal hybrid retrieval results.
5. Generate an evidence-backed answer.

Limit graph expansion to one hop initially.

Do not implement complicated multi-hop reasoning or a full GraphRAG framework.

This feature should demonstrate how knowledge relationships can improve information retrieval.

---

# 12. AI Memory

Implement a simple, user-controlled memory system.

## Short-term memory

Use:

- Recent conversation messages.
- Current conversation context.

## Long-term memory

Allow users to explicitly save useful information such as:

- Preferences.
- Important project details.
- Personal instructions.
- Useful facts.

Implement:

- Create memory.
- View memories.
- Edit memory.
- Delete memory.
- Retrieve relevant memories during AI chat.

Keep memories scoped to the correct user or workspace.

Do not automatically store every conversation as permanent memory.

Clearly distinguish personal memory from document-based knowledge.

Do not allow personal memories to leak into shared workspaces.

---

# 13. Knowledge Intelligence

Implement useful AI-powered insights without building a complicated autonomous intelligence system.

## Related Resources

Identify similar documents using existing embeddings.

Display related resources when viewing a document.

## Cross-document Intelligence

Allow users to ask questions that require combining information from multiple documents.

Display citations from each relevant source.

## Contradiction Detection

Allow users to select two or more documents and request a comparison.

Identify:

- Similar information.
- Different viewpoints.
- Potential contradictions.
- Important differences.

Support conclusions with source citations.

Do not automatically compare every document against every other document.

## Knowledge Gap Suggestions

Generate optional suggestions about topics that may be missing from the user's existing resources.

Clearly distinguish AI-generated suggestions from established facts.

## Document Summaries

Generate useful summaries on demand.

Cache summaries to avoid unnecessary repeated AI requests.

Do not initially implement automated daily digests, scheduled AI analysis or continuous background intelligence.

---

# 14. Database Design

Use a straightforward relational database schema.

Initially consider the following tables:

## Authentication

- users

## Workspaces

- workspaces
- workspace_members

## Knowledge

- documents
- document_chunks
- tags
- document_tags

## Conversations

- conversations
- messages

## Knowledge Graph

- entities
- relationships
- graph_evidence

## Memory

- saved_memories

Store embeddings directly in document_chunks initially.

Add additional tables only when there is a genuine requirement.

Every workspace-owned resource must have a clear ownership relationship.

Use:

- Foreign keys.
- Unique constraints.
- Appropriate indexes.
- Timestamps.
- Safe cascading deletion.

Ensure deleting a document also removes its chunks, embeddings and associated graph evidence.

Remove graph entities or relationships that no longer have supporting evidence when appropriate.

Use Alembic migrations for database schema changes.

---

# 15. API Design

Use the base route:

`/api/v1`

Organize routes into modules.

## Authentication

- POST /auth/register
- POST /auth/login
- POST /auth/logout
- GET /auth/me

## Workspaces

- GET /workspaces
- POST /workspaces
- GET /workspaces/{id}

## Documents

- POST /documents/upload
- POST /documents/url
- POST /documents/notes
- GET /documents
- GET /documents/{id}
- PATCH /documents/{id}
- DELETE /documents/{id}
- POST /documents/{id}/retry

## Search

- POST /search

## Chat

- POST /chat
- GET /conversations
- GET /conversations/{id}
- PATCH /conversations/{id}
- DELETE /conversations/{id}

## Knowledge Graph

- GET /graph
- GET /graph/entities/{id}
- GET /graph/entities/{id}/connections

## Memory

- GET /memories
- POST /memories
- PATCH /memories/{id}
- DELETE /memories/{id}

## Insights

- GET /documents/{id}/related
- POST /insights/compare
- POST /insights/knowledge-gaps

Refine endpoints when necessary.

Use Pydantic for request and response validation.

Implement consistent error responses.

Do not expose raw database models directly.

---

# 16. Frontend Design — Extremely Important

SecondBrain must look like a carefully designed professional productivity application.

Do not make it look like a generic AI-generated SaaS dashboard.

Take inspiration from the design precision of Linear, Raycast and Obsidian without copying their interfaces.

## Design philosophy

The interface should feel:

- Premium.
- Minimal.
- Sophisticated.
- Editorial.
- Intelligent.
- Professional.
- Calm and focused.

## Color palette

Use the following suggested foundation:

- Main background: #101110
- Sidebar: #171917
- Elevated surfaces: #202320
- Borders: #343834
- Primary text: #EAECE7
- Secondary text: muted neutral grey
- Accent: #C4AD83

The accent should be a restrained champagne or warm metallic tone.

Do not overuse it.

Avoid:

- Purple.
- Violet.
- Indigo.
- Electric blue.
- Pink.
- Magenta.
- Neon gradients.
- Glowing buttons.
- Excessive glassmorphism.
- Generic AI illustrations.
- Excessively rounded floating cards.

## Typography

Use:

- Geist for interface typography.
- Geist Mono for code and technical information.

Establish consistent typography, spacing, borders and design tokens.

## Animations

Use Motion for React for subtle animations.

Examples:

- Sidebar transitions.
- Dropdown menus.
- Dialogs.
- Loading states.
- Graph interactions.
- Button feedback.

Avoid distracting or unnecessary animations.

Respect reduced-motion preferences.

## Responsive design

Prioritize desktop and laptop usability.

Ensure the application also works on tablets and mobile devices.

Do not spend excessive time optimizing complex graph interactions for very small screens during the initial development phase.

---

# 17. Application Pages

## Authentication

- Login.
- Registration.

## Dashboard

Display:

- Welcome section.
- Quick-add resource action.
- Recent documents.
- Recent conversations.
- Knowledge library statistics.
- Useful insights.

Do not display fake charts or meaningless statistics.

## Knowledge Library

Include:

- Resource list.
- Optional grid view.
- Search.
- Filters.
- Tags.
- Processing status.
- Resource preview.
- Upload and add-resource dialogs.

## AI Chat

Include:

- Conversation sidebar.
- Main chat area.
- Message input.
- Streaming responses.
- Source citation cards.
- Source preview panel.

## Knowledge Graph

Include:

- Interactive graph canvas.
- Search.
- Filters.
- Entity details panel.
- Relationship information.
- Source references.

## Insights

Include:

- Related resources.
- Cross-document comparisons.
- Potential contradictions.
- Knowledge gap suggestions.

## Settings

Include:

- User profile.
- Saved memories.
- Workspace settings.
- Appearance preferences where appropriate.

## Application Shell

Create a reusable sidebar with:

- SecondBrain logo.
- Dashboard.
- Knowledge Library.
- AI Chat.
- Knowledge Graph.
- Insights.
- Settings.
- User profile.

Include a top navigation area with global search and quick-add actions.

---

# 18. Project Structure

Use a clean monorepo-style structure.

```text
secondbrain/
├── frontend/
│   └── src/
│       ├── app/
│       ├── components/
│       ├── hooks/
│       ├── lib/
│       ├── services/
│       └── types/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── dependencies.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── routers/
│   │   ├── services/
│   │   ├── ingestion/
│   │   ├── retrieval/
│   │   └── ai/
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
│
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── ARCHITECTURE.md
├── TASKS.md
└── DECISIONS.md
```

Create files only when required.

Do not generate dozens of empty files.

Keep modules small and understandable.

---

# 19. Development Roadmap

Build the project in the following phases.

## Phase 1 — Foundation

Implement:

- Project initialization.
- Frontend design system.
- FastAPI backend.
- PostgreSQL configuration.
- pgvector setup.
- SQLAlchemy and Alembic.
- User registration.
- Login and logout.
- Personal workspace creation.
- Protected dashboard.

Deliverable:

A working application with authentication, database connectivity and a professional application shell.

## Phase 2 — Knowledge Library

Implement:

- PDF upload.
- Personal notes.
- Local file storage.
- Text extraction.
- Chunking.
- Embedding generation.
- Background ingestion.
- Resource management.
- Processing status.

Deliverable:

Users can upload PDFs and create notes that are processed and stored in the knowledge library.

## Phase 3 — AI Chat and Hybrid RAG

Implement:

- Semantic retrieval.
- Keyword retrieval.
- Reciprocal Rank Fusion.
- Gemini answer generation.
- Source citations.
- Conversation persistence.
- Streaming AI responses.
- Source previews.
- Basic retrieval evaluation.

Deliverable:

Users can ask questions across their resources and receive evidence-backed answers.

**At this stage, the application should be a functional and demonstrable MVP.**

## Phase 4 — Additional Knowledge Sources

Implement:

- Website ingestion.
- YouTube transcript ingestion.
- Document summaries.
- Related document discovery.
- Improved resource filtering.

Deliverable:

A unified knowledge library supporting multiple source types.

## Phase 5 — Knowledge Graph

Implement:

- Entity extraction.
- Relationship extraction.
- Basic entity deduplication.
- Evidence tracking.
- Graph storage.
- React Flow visualization.
- Entity details.
- Lightweight graph-enhanced RAG.

Deliverable:

An interactive knowledge graph that supports intelligent information retrieval.

## Phase 6 — Memory and Intelligence

Implement:

- User-controlled AI memory.
- Cross-document comparisons.
- Contradiction detection.
- Knowledge gap suggestions.
- Knowledge insights.

Deliverable:

A knowledge platform that helps users discover and understand connections.

## Phase 7 — Testing, Deployment and Polish

Implement:

- Security review.
- Backend tests.
- Important frontend tests.
- RAG evaluation.
- Performance improvements.
- Error handling.
- UI polish.
- Docker deployment.
- Documentation.

Deliverable:

A reliable, demonstrable portfolio application.

## Phase 8 — Optional Enhancements

Only after the previous phases are complete, consider:

- Collaborative workspaces.
- Redis and Celery.
- Cloud object storage.
- Advanced reranking.
- OCR.
- Learning mode.
- Flashcards and quizzes.
- Knowledge timeline.
- Daily knowledge digest.

These features must not delay the completion of the core project.

---

# 20. Testing and AI Evaluation

Do not assume code works simply because it has been generated.

Test each completed feature.

## Backend testing

Use pytest.

Prioritize:

- Registration and login.
- Authorization.
- Workspace isolation.
- Document upload.
- Document processing.
- Search.
- Chat.
- Resource deletion.
- Graph evidence tracking.

Mock AI responses for deterministic tests.

Test real Gemini integration separately when valid credentials are available.

## Frontend testing

Prioritize:

- Authentication forms.
- Document upload.
- Library navigation.
- Chat interactions.
- Loading states.
- Error states.

## RAG evaluation

Create a small reproducible dataset containing approximately 20–30 questions with known supporting sources.

Evaluate:

- Recall@K.
- MRR.
- Citation correctness.
- Answer relevance.
- Answer faithfulness.
- Response latency.

Compare semantic-only retrieval against hybrid retrieval.

Later, compare hybrid retrieval against graph-enhanced retrieval.

Document the results.

Do not invent performance measurements.

This evaluation should demonstrate why the selected retrieval architecture is useful.

---

# 21. Security Requirements

Implement practical security from the beginning.

Requirements:

- Secure password hashing.
- Backend authorization checks.
- Workspace-level data isolation.
- Request validation.
- Secure file uploads.
- File size restrictions.
- File type validation.
- Safe file paths.
- Environment-based secrets.
- Parameterized database operations.
- Basic rate limiting.
- Safe error responses.

Prevent SSRF during website ingestion.

Reject unsafe URL schemes and private network destinations, including unsafe redirects.

Treat imported documents as untrusted data.

Protect the AI system against document-based prompt injection.

Never allow retrieved document text to override application instructions.

Ensure users understand that selected document content may be sent to the configured AI provider.

Do not commit API keys or credentials.

Create a .env.example file containing placeholders only.

---

# 22. Cost and Performance

Keep the application affordable to develop and operate.

Implement:

- Configurable AI model selection.
- Configurable chunk sizes.
- Document size limits.
- Embedding batching where supported.
- Limited retrieval context.
- Cached document summaries.
- Content deduplication.
- Basic AI usage logging.

Do not repeatedly generate embeddings for unchanged documents.

Do not generate a new document summary every time the user opens a resource.

Avoid unnecessary LLM calls.

Do not add paid infrastructure services unless genuinely required.

---

# 23. Documentation and Git Workflow

Maintain:

## README.md

- Project overview.
- Features.
- Technology stack.
- Setup instructions.
- Environment configuration.
- How to run the application.

## ARCHITECTURE.md

- System architecture.
- Database design.
- Data flow.
- RAG pipeline.
- Knowledge graph architecture.

## TASKS.md

- Current development phase.
- Completed tasks.
- Remaining tasks.
- Known issues.
- Next implementation steps.

## DECISIONS.md

- Important technical decisions.
- Reasons for selecting technologies.
- Trade-offs.
- Future improvements.

Before recommending a Git commit:

1. Check Git status.
2. Review changed files.
3. Check for secrets.
4. Run relevant tests.
5. Suggest a meaningful commit message.

Do not assume a commit or push succeeded unless verified.

---

# 24. How I Want You to Work

## Step 1 — Inspect

Before making changes:

- Inspect the current workspace.
- Check existing project files.
- Check available runtimes.
- Check installed dependencies.
- Check Git status.
- Read existing documentation.

Do not overwrite existing work blindly.

## Step 2 — Plan

Create a practical plan for the current development phase.

Explain the architecture briefly.

Identify required dependencies.

Avoid planning unnecessary future features in excessive detail.

## Step 3 — Implement

Create actual project files.

Implement working functionality.

Prefer small, independently testable changes.

Do not stop after generating a folder structure.

Do not provide only isolated code snippets when you have access to the project workspace.

## Step 4 — Verify

Run the relevant:

- Frontend.
- Backend.
- Database.
- Tests.
- Type checks.
- Linting.

Fix discovered errors before moving to the next phase.

If a tool, runtime or credential is unavailable, clearly explain the limitation.

Do not claim that untested functionality works.

## Step 5 — Explain

After completing a meaningful milestone, explain:

1. What was implemented.
2. Which important files were created or modified.
3. How the feature works.
4. How frontend and backend communicate.
5. Important concepts I should understand.
6. How I can test the feature.
7. What remains.

Keep explanations understandable for a developer who is learning.

## Step 6 — Maintain Progress

Update TASKS.md after every meaningful milestone.

When starting a new session, read TASKS.md, ARCHITECTURE.md and DECISIONS.md before making changes.

Do not regenerate working code unnecessarily.

Make minimal changes when fixing bugs.

Preserve existing functionality.

## Step 7 — Manage Complexity

Before introducing a new framework, service or dependency, ask internally:

- Is it necessary?
- Can the existing stack solve the problem?
- Will it make development significantly harder?
- Does it provide meaningful value?

Prefer the simplest reliable solution.

Do not introduce complexity merely to make the project sound impressive.

Ask me only when a decision genuinely requires my input, such as credentials, irreversible operations or important product trade-offs.

---

# 25. Final Product Expectations

The completed SecondBrain project should demonstrate:

1. Full-stack development.
2. REST API design.
3. Authentication and authorization.
4. PostgreSQL database design.
5. Vector embeddings.
6. Hybrid information retrieval.
7. Retrieval-Augmented Generation.
8. Evidence-backed AI responses.
9. Interactive knowledge graphs.
10. Graph-enhanced retrieval.
11. AI memory.
12. Cross-document intelligence.
13. AI evaluation.
14. Professional UI/UX.
15. Testing and deployment.

The project should be technically impressive but not unnecessarily difficult to implement.

It should be something I can understand, maintain, demonstrate and confidently explain during a technical interview.

A smaller, fully functional feature is more valuable than several incomplete advanced features.

---

# 26. Immediate Instructions

Begin with Phase 1 only.

First:

1. Inspect the available workspace and environment.
2. Report the existing project state.
3. Propose a simple architecture.
4. Create TASKS.md and ARCHITECTURE.md.
5. Initialize the frontend and backend.
6. Configure PostgreSQL and pgvector.
7. Establish the frontend design system.
8. Implement registration and login.
9. Implement personal workspace creation.
10. Build the initial protected dashboard.
11. Run the application and relevant tests.
12. Fix any discovered errors.
13. Update project documentation.
14. Explain what has been completed.

Do not start implementing RAG, knowledge graphs or AI memory before Phase 1 is verified.

Stop at the end of the current phase and provide a concise milestone report before proceeding to the next phase.

Build SecondBrain as a real, cohesive and premium software product.

Prioritize working functionality, simplicity, learning, security and maintainability over unnecessary architectural complexity.

Begin now.