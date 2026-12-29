# SecondBrain

SecondBrain is a personal knowledge library for asking questions across PDFs and notes. Its goal is to make generated answers easy to check. Open a source card to read the supporting quote, see the surrounding passage and locate the original PDF page.

**Phase 3.1 MVP** · [Architecture](ARCHITECTURE.md) · [Evaluation](backend/evaluation/README.md) · [Screenshots](docs/screenshots/README.md) · [Decisions](DECISIONS.md)

![A Gemini answer grounded in a team note and the second page of a PDF](docs/screenshots/chat.png)

## What works

- **Private workspace** with registration, sign-in, expiring HttpOnly sessions, profile and server-side authorization.
- **Knowledge library** with PDF uploads, editable notes, tags, filters, title search, duplicate detection, previews and ingestion retries.
- **AI Chat** with library-wide or document-specific questions, streamed Markdown, tables, highlighted code, copy, follow-ups, citation previews and an insufficient-evidence response.
- **Conversation history** with automatic saving, renaming and deletion. Desktop and mobile layouts share charcoal and emerald controls, keyboard navigation and reduced-motion support.

| Library | Source preview |
| --- | --- |
| ![Knowledge library](docs/screenshots/library.png) | ![Cited PDF excerpt](docs/screenshots/chat-preview.png) |

[View mobile chat](docs/screenshots/chat-mobile.png) · [Try the new chat view](docs/screenshots/chat-start.png)

## Architecture and stack

```mermaid
flowchart LR
    UI[Next.js] -->|Same-origin requests| API[FastAPI]
    API -->|Sessions, library, retrieval, chat| DB[(PostgreSQL + pgvector)]
    API -->|Original PDFs| Files[Private local storage]
    API -->|Embeddings and generation| Gemini[Gemini API]
    API -->|Optional embeddings| Local[Model2Vec]
    API -->|Server-sent events| UI
```

| Layer | Tools |
| --- | --- |
| Interface | Next.js App Router, React, TypeScript, Tailwind CSS, Lucide, Motion, Geist, React Markdown |
| API | FastAPI, Pydantic, SQLAlchemy, Psycopg, Alembic, Argon2id, PyJWT |
| Ingestion and AI | PyMuPDF, Google Gen AI SDK, Model2Vec |
| Storage and ranking | PostgreSQL, pgvector, full-text search, GIN and JSONB |
| Verification | pytest, Ruff, Playwright, axe-core, ESLint and TypeScript |

### How hybrid retrieval works

1. The API extracts text page by page, creates overlapping chunks and batches embeddings. PostgreSQL stores each vector with its model, document, page and searchable text.
2. A factual question is embedded once. Authorization, selected resources, processing state and vector compatibility constrain retrieval. PostgreSQL ranks up to 16 candidates by cosine distance and up to 16 by English keyword relevance.
3. Reciprocal Rank Fusion adds `1 / (60 + rank)` per list. The top five usually supply context. Explicit multi-source queries reserve a semantic candidate per document. The prompt includes a bounded recent history from the same source selection.
4. Broad requests about selected resources use document order and skip query embedding. Short selections fit in a shared 24,000-character budget. Longer ones use samples across the documents. Follow-ups use recent context from the same selection.
5. Gemini selects excerpt IDs before the answer. The server validates each ID, retrieves the exact quotation and page, streams answer text and saves the completed exchange.

**Try a summary** by selecting a PDF in [AI Chat](http://localhost:3000/chat). Ask "Give me the key points" followed by "Explain the previous answer in more detail." Open a card to check the evidence. If a service fails, Retry keeps the draft and selection and reuses a request ID to recover any already committed answer.

## Run locally

**Verified setup** uses Windows, Python 3.13, Node.js 24 and PostgreSQL 18.7 with pgvector 0.8.1 on Ubuntu under WSL 2. **Docker Compose remains untested.** The instructions below use PowerShell from the repository root.

### 1. Prepare PostgreSQL and configuration

Install PostgreSQL and a matching pgvector package in WSL 2. Start the database and provision a dedicated role and database. For a standard Ubuntu installation, the following example prompts for the database password. Skip provisioning if the database already exists.

```bash
sudo service postgresql start
sudo -u postgres createuser --pwprompt secondbrain
sudo -u postgres createdb --owner=secondbrain secondbrain
sudo -u postgres psql -d secondbrain -c 'CREATE EXTENSION IF NOT EXISTS vector'
sudo -u postgres psql -d secondbrain -c 'SHOW port'
```

Copy the template once. Match POSTGRES_PORT to the port reported above (often 5432, verified local instance 5434). Fill POSTGRES_PASSWORD, JWT_SECRET and GEMINI_API_KEY in the ignored root .env. Generate a unique signing secret with a password manager or the following local command.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -c "import secrets; print(secrets.token_hex(32))"
```

| Variable | Configuration |
| --- | --- |
| POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD | Database connection. The template defaults to loopback port 5433 for a Compose database exposed to the host. |
| JWT_SECRET, SESSION_MINUTES | At least 32 characters for signing. Sessions default to 60 minutes. Rotation invalidates all sessions. |
| APP_ORIGIN, COOKIE_SECURE | Exact browser origin http://localhost:3000 for local HTTP. Enable secure cookies for HTTPS. |
| API_ORIGIN | Next.js server environment at build and runtime. Default http://127.0.0.1:8000. The verified setup uses 8001. |
| GEMINI_API_KEY, GEMINI_CHAT_MODEL | Server-only key and configurable generation model, default gemini-3.1-flash-lite. Check [provider pricing](https://ai.google.dev/gemini-api/docs/pricing) before running live tests. |
| EMBEDDING_PROVIDER, GEMINI_EMBEDDING_MODEL | Default gemini with gemini-embedding-2 at 768 dimensions. See [embedding guidance](https://ai.google.dev/gemini-api/docs/embeddings). |
| MAX_PDF_MB, CHUNK_SIZE, CHUNK_OVERLAP | Defaults of 10 MB, 800 approximate tokens and 100 tokens of overlap. |

### 2. Start the API

```powershell
Set-Location backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --port 8001 --no-proxy-headers
```

Migration 004 adds full-text indexing and conversation storage. Apply 005 for retry protection before starting the updated API. Existing embeddings remain compatible. Use one API worker. Restart it after changing the root .env.

### 3. Start the frontend in another terminal

```powershell
Set-Location frontend
npm.cmd ci
$env:API_ORIGIN = "http://127.0.0.1:8001"
npm.cmd run dev
```

For a production-mode local preview, run `npm.cmd run build` then `npm.cmd start` with the same API_ORIGIN in place of the dev command. Stop the dev server first.

Open [health](http://localhost:3000/api/v1/health) to verify the proxy, API and vector database. [API docs](http://127.0.0.1:8001/docs) describe the routes. Register at [localhost:3000/register](http://localhost:3000/register) or [sign in](http://localhost:3000/login). Use the exact configured browser origin for writes.

### 4. Try a question

In the [library](http://localhost:3000/library), create a note saying “Maya Soto coordinates Project Harbor.” Upload a text PDF that gives the pilot date and location. Wait for both to complete. In [AI Chat](http://localhost:3000/chat), ask who coordinates the project and where it opens. Inspect both cards. Choose just the note and ask for the pilot date to test missing evidence. Refresh, reopen the conversation and try renaming it.

### Optional Docker Compose setup

With Docker Desktop running and Compose v2 installed, configure .env as above and run `docker compose up --build` from the root. This configuration targets PostgreSQL 17 with pgvector, API port 8000, web port 3000 and host database port 5433. It creates separate volumes. Use `docker compose down` to stop. This path has not been verified.

## Testing and evaluation

The Phase 3.1 run passed **34 backend tests** including all three opt-in provider checks, and **six Edge browser tests** against the production build. Ruff, dependency checks, Alembic schema comparison, TypeScript, ESLint and Next.js build passed. The browser suite checks chat with axe-core at 1440, 820 and 390 CSS pixels. This is automated coverage. Rate limits, timeouts and service errors are simulated. Live Gemini checks used a two-page test PDF, a note and a separate user-provided PDF. Private documents and conversations are excluded from this repository.

Run the following against a migrated development database. Use a separate test instance without active ingestion. Live checks use provider quota. Omit the two LIVE flags for the offline AI fixtures. The switch test also loads local weights.

```powershell
Set-Location backend
$env:LIVE_GEMINI = "1"
$env:LIVE_MODEL_SWITCH = "1"
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check app tests migrations evaluation
.venv/Scripts/ruff format --check app tests migrations evaluation
.venv/Scripts/python -m pip check
.venv/Scripts/python -m alembic check
.venv/Scripts/python -m evaluation.run
```

From frontend with both services running, run `npm.cmd run lint`, `npm.cmd run typecheck` and `npm.cmd test`. Install Chromium with `npx.cmd playwright install chromium` first or use `$env:BROWSER_CHANNEL="msedge"` for installed Edge. Browser tests create disposable accounts and use Gemini. Set CHAT_SHOTS=1 to refresh chat captures.

The original Phase 3 factual retrieval benchmark below does not measure summary completeness.

| 20 synthetic questions | Recall@1 | Recall@5 | MRR | Mean retrieval |
| --- | ---: | ---: | ---: | ---: |
| Semantic only | 95% | 100% | 0.975 | 48.25 ms |
| Hybrid | 95% | 100% | 0.975 | 52.36 ms |

Both methods returned the same expected-source ranks. Hybrid retrieval took 4.11 ms longer on average. Each method cited the expected source and included the requested fact on the four questions sampled for answer generation. See [method, timings and limitations](backend/evaluation/README.md) and [raw results](backend/evaluation/results.json).

## Privacy and limitations

- Gemini receives extracted text for remote embedding, and questions, recent context and retrieved excerpts for generation. Original PDFs stay in backend/storage. Back up that directory and the database together. Keep credentials in .env.
- Local embeddings use minishlab/potion-base-8M at 256 dimensions. Generation still requires Gemini. Before switching, stop the API, back up the database, change EMBEDDING_PROVIDER and run `.venv/Scripts/python -m app.reembed` from backend. Startup checks model and dimension compatibility. Rebuilding with Gemini sends affected chunk text to Google.
- Only unlocked text PDFs and notes are supported. Limits include 300 pages, 100,000 note characters and 500 chunks per resource. Keyword analysis uses English. Ingestion uses in-process tasks with manual retries.
- Quotes are checked against retrieved text. Review the evidence for interpretation errors. Prompt-injection defenses cannot guarantee correctness. Historical answers and quotations survive resource deletion until the conversation is deleted.
- This single-worker MVP uses local files and in-process rate limits. Public deployment needs operational hardening. Provider quotas and network interruptions can delay or stop generation.

## Roadmap

Phases 1–3.1 cover authentication, the knowledge library, the approved interface refinement and hybrid chat. Phase 4 is pending approval and would add web sources, transcripts, summaries and related resources. Graph exploration, long-term memory and deployment work are later milestones. See [progress](TASKS.md) and the [original project specification](PROJECT_SPEC.md).
