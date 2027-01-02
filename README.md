# SecondBrain

SecondBrain is a personal knowledge library for asking questions across PDFs, notes, websites and YouTube transcripts. Its goal is to make generated answers easy to check. Open a source card to read the supporting quote, see the surrounding passage and open the cited page, article or video segment.

**Phase 6** · [Architecture](ARCHITECTURE.md) · [Evaluation](backend/evaluation/README.md) · [Screenshots](docs/screenshots/README.md) · [Decisions](DECISIONS.md)

![Arctic Silver dashboard](docs/screenshots/silver-dashboard.png)

## Personalization and synthesis

Run `alembic upgrade head` through revision 014 using the backend environment. Existing resources need no rebuild.

- In [AI Chat](http://localhost:3000/chat), start a message with “Remember that I prefer brief replies in French.” The acknowledgment appears after saving. Open [Memory](http://localhost:3000/memory) to review its origin, edit, search, filter or remove it. Turn **Use memory in chat** off to pause retrieval. Memory personalizes grounded replies. A library question still needs source evidence.
- For an optional suggestion, choose **New memory**, enter a short non-sensitive draft, then **Suggest from draft**. Gemini receives that draft. Approve or reject the proposed text. Saving sends the text to the configured embedding provider. Removing a memory leaves existing chat history intact. Never enter secrets.
- In [Insights](http://localhost:3000/insights), choose two to six indexed resources and generate a comparison. Open a citation to check the original passage. Reports include interpretations, gaps, questions and possible disagreements when supported. The latest twelve reports are listed. Identical selections reuse saved results. Changes to source content or title and source deletion clear affected reports.
- The comparison uses sampled passages. A report can omit relevant material. Review quoted evidence before relying on conclusions. A direct conflict label cannot determine which claim is true.

## What works

- **Private workspace** with registration, sign-in, expiring HttpOnly sessions, profile and server-side authorization.
- **Knowledge library** with PDF uploads, editable notes, public articles, video transcripts, tags, filters, title search, duplicate detection, previews and ingestion retries.
- **Resource previews** with cached Gemini summaries, key concepts, takeaways and related sources from the same workspace.
- **Knowledge Graph** with a searchable React Flow map, source-backed connections, one-hop exploration and optional chat expansion.
- **AI Chat** with library-wide or document-specific questions, streamed Markdown, adaptive comparisons and notes, highlighted code, KaTeX math, copy, stop, regeneration of the latest response, follow-ups, inline citations and grouped passage previews and an insufficient-evidence response.
- **Conversation history** with automatic saving, renaming and deletion. Desktop and mobile layouts share Arctic Silver controls, keyboard navigation and reduced-motion support.

| Library | Source preview |
| --- | --- |
| ![Knowledge library](docs/screenshots/silver-library.png) | ![Graph evidence](docs/screenshots/graph-evidence.png) |

[View mobile chat](docs/screenshots/chat-mobile.png) · [Try the new chat view](docs/screenshots/silver-chat.png)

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
| Ingestion and AI | PyMuPDF, Beautiful Soup, urllib3, Google Gen AI SDK, Model2Vec |
| Storage and ranking | PostgreSQL, pgvector, full-text search, GIN and JSONB |
| Verification | pytest, Ruff, Playwright, axe-core, ESLint and TypeScript |

### How hybrid retrieval works

1. The API extracts pages, article text, notes or timed transcript passages, creates overlapping chunks and batches embeddings. PostgreSQL stores each vector with its model, document, page and searchable text.
2. A factual question is embedded once. Authorization, selected resources, processing state and vector compatibility constrain retrieval. PostgreSQL ranks up to 16 candidates by cosine distance and up to 16 by English keyword relevance.
3. Reciprocal Rank Fusion adds `1 / (60 + rank)` per list. Chat targets four, five or up to ten passages for brief, standard or expanded answers. Explicit multi-source queries reserve a semantic candidate per document. The prompt includes a bounded recent history from the same source selection.
4. Broad requests about selected resources use document order and skip query embedding. Short selections fit in a shared 24,000-character budget. Longer ones use samples across the documents. Follow-ups use recent context from the same selection.
5. Gemini selects supporting IDs before each answer block. The server validates every ID against original excerpts, assigns clickable references and saves the complete exchange. Expand the disclosure on a source card to inspect its passages.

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
| GEMINI_EMBED_RPM, GEMINI_EMBED_TPM, GEMINI_EMBED_RPD | Local embedding caps of 75 inputs/minute, 24,000 estimated tokens/minute and 850 inputs/Pacific day |
| GEMINI_CHAT_RPM | 12 generation requests/minute per configured model across chat, summaries and graph jobs |
| GRAPH_AUTO, GRAPH_CHUNKS, GRAPH_BATCH | Automatic generation for new resources (true), sampled chunks per pass (9, range 1–12), manual queue batch (10, range 1–25). |
| SUPADATA_API_KEY, SUPADATA_REQUEST_LIMIT | Optional server key. Default 90 initial native requests per rolling 31 days across the installation. Use 0 to disable. |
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

Migration 004 adds full-text indexing and conversation storage. Apply through 010 for graph storage, caption request accounting, retry protection, external source metadata, timestamps, summaries and workspace URL uniqueness. Existing embeddings remain compatible. Use one API worker. Restart it after changing the root .env.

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

### 5. Import public sources

In **Add resource**, choose **Website** and import [Introduction to Web Accessibility](https://www.w3.org/WAI/fundamentals/accessibility-intro/). Then choose **YouTube** and import [W3C WAI's introductory video](https://www.youtube.com/watch?v=20SHvU2PKsM). Wait for both to complete. Open the article, generate a summary, reopen it to see the saved result and follow the related video. Select both in chat and ask how accessibility helps people with disabilities. Open the source cards to check the article and jump to a caption group.

**YouTube coverage.** Standard, short and Shorts links identify a video. oEmbed metadata is saved even if captions fail. Automatic discovery checks publisher listings for W3C WAI and the [3Blue1Brown caption archive](https://github.com/3b1b/captions). It also checks Lex Fridman episode listings for an exact video ID and an explicit timed transcript link. The archive is no longer maintained. Public playback alone does not mean the app has transcript access.

**Optional Supadata fallback.** Set SUPADATA_API_KEY in the root .env and restart the API. When a publisher has no usable transcript, the backend sends the canonical video URL and optional preferred language to [Supadata](https://docs.supadata.ai/get-transcript). Native mode only retrieves existing captions. No media download, AI transcription, translation or automatic recharge is enabled by the application. Supply authorized captions directly to skip discovery. Without a key the publisher and assisted paths work independently.

[Free tier](https://supadata.ai/pricing) at verification offered 100 monthly credits and one request per second. A native transcript costs one credit. The local limit can be set from 0 to 100. It conservatively counts initial attempts including failures and survives restarts and document deletion. External usage and account billing periods may differ. Check the provider dashboard for the actual balance. Failed automatic requests have a two-minute cooldown per resource. Completed downloads are reused during embedding retries.

**When assistance is required**, open the failed video and use **Add captions or transcript**. Open YouTube or the [Tactiq tool](https://tactiq.io/tools/youtube-transcript) yourself, copy permitted captions with times, paste and select **Retry**. Provide a public VTT/SRT URL, a compatible publisher page with a matching video and caption track, a local UTF-8 VTT/SRT/TXT/JSON file, or authorized pasted text. You can use human or machine-generated captions in these formats. Lines such as `0:29 Keyboard navigation` retain the start time of each group. Untimed text links to the video without a timestamp. If an import fails, supply captions and choose **Retry** in the same resource. Until readable content is available the resource stays out of search and chat. No extra API key, media download or speech service is used.

**Multilingual imports.** Choose a preferred language. For publisher and JSON track lists the fallback is English, Hindi and then another available language. Supadata chooses the available track when given a preference. Inspect the returned language in the preview. The importer accepts exported JSON cue arrays with `text`, `start` and optional `duration` in seconds. Check the video before attaching a bare array. It cannot prove video identity or whether captions were generated. Keep private exports in the ignored `local_transcripts/` folder. Importing sends content to the configured embedding provider. Summaries and chat send selected evidence to Gemini.

**Try conversational follow-ups.** Ask a comparison question, then ask for a deeper explanation, a table or a shorter version. Use the numbered references to inspect the exact excerpts. Regenerate replaces the latest reply using its original selection. Stop cancels the browser stream. A response that finished saving just before disconnection can still appear on reload.

[Import form](docs/screenshots/import-video.png) / [Summary](docs/screenshots/summary.png) / [Timestamp citation](docs/screenshots/video-citation.png) / [Mobile preview](docs/screenshots/sources-mobile.png) / [W3C source credits](docs/screenshots/README.md#phase-4-public-sources)

### Optional Docker Compose setup

With Docker Desktop running and Compose v2 installed, configure .env as above and run `docker compose up --build` from the root. This configuration targets PostgreSQL 17 with pgvector, API port 8000, web port 3000 and host database port 5433. It creates separate volumes. Use `docker compose down` to stop. This path has not been verified.

## Knowledge graph

![Knowledge graph with source evidence](docs/screenshots/graph-evidence.png)

1. Open **Knowledge Graph** at [/graph](http://localhost:3000/graph). Existing libraries start with no queued work. Open **Resources** to generate one existing resource or queue a bounded batch. Rebuild requires confirmation and refreshes one batch at a time.
2. New indexed resources queue automatically with Gemini configured. Graph generation sends sampled excerpts to Gemini and can consume quota. Disable automatic calls with `GRAPH_AUTO=false`. The document remains usable if generation fails. Retry from **Resources**.
3. Select a node, inspect the supporting excerpts, then use **Explore neighbors**. Select a relationship for its evidence. Open the resource title to inspect the original. Use the search, entity, resource or relationship filters, drag nodes, zoom or fit the canvas. Large views are paged.
4. In **AI Chat**, leave **Graph** enabled for bounded expansion when relevant. The **Knowledge graph enhanced** indicator means a verified citation came from an added passage. A graph match alone does not trigger it. Toggle Graph off to use hybrid retrieval alone.

[Workspace view](docs/screenshots/graph-workspace.png) · [Mobile filters](docs/screenshots/graph-mobile.png) · [Evaluation](backend/evaluation/README.md#phase-5)

### Phase 5.2

Graph publication reconciles equivalent technical terms within each workspace. To update an older installation without rebuilding or sending material to Gemini, stop the API, back up PostgreSQL and run `python -m app.graph.canonical` from the backend environment. This one-time data repair consolidates derived graph IDs and retains source evidence. The graph repair itself requires revision 012.

The workspace count shows all entities and links. View counts describe the visible page. Connected neighborhoods are grouped before pagination. Use **Explore neighbors** when a component crosses the page boundary. The rebuild dialog describes replacement and can be dismissed with Escape.

Chat favors a direct opening. Explicit steps and numbered lists retain numbering. A deeper explanation uses the previous topic and its scope. [Phase 5.2 results](backend/evaluation/README.md#phase-52) cover the changed behavior and limitations.

### Phase 5.1

Revision 012 introduced incremental graph sampling. No embedding rebuild is required. Select **Resources → Enrich** on a sampled resource with remaining chunks to run another bounded pass. **Hide isolated** limits results to entities with relationships in the selected scope. A neighbor may be on a different page. Use **Explore neighbors** to focus on one entity.

Chat adapts its depth to the request. Try asking how two concepts interact, then request a detailed explanation. The default `GEMINI_CHAT_MODEL=gemini-3.1-flash-lite` remains the tested fallback. Restore this value and restart if another model is unreliable. Embedding 2 stays at 768 dimensions. [Evaluation notes](backend/evaluation/README.md#phase-51) compare three configurations and two equal-budget graph tests.

The [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) apply per project. Daily limits reset at midnight Pacific time. Verify your own [AI Studio limits](https://aistudio.google.com/rate-limit). The application cannot see other clients or calls before tracking started. Its conservative local thresholds can stop work early. A quota failure preserves completed batches. Retry after capacity returns.

### Phase 5 verification

A disposable workspace containing a test PDF, personal note, public W3C WAI article and captioned WAI video produced 21 entities, 7 distinct relationships and 35 evidence records. Web accessibility appeared across all four resources. The article required a retry and supplied entities only. Labels can remain separate when extraction assigns different types. Sampling can miss relationships, and literal excerpt checks cannot prove every interpretation.

In 12 synthetic questions both methods reached Recall@1 of 0.7083, Recall@5 of 1.0 and MRR of 1.0. No new passages were added. Mean retrieval time increased from 54.832 to 70.197 ms. A separate six-fact diagnostic added a needed reporting passage and a nonessential logging passage. The graph path had room for two extra passages. This does not demonstrate better ranking at the same context budget.

All 81 backend tests passed with live flags. The production Edge run passed nine of eleven workflows, including both graph workflows. The PDF-and-note and comparison flows passed on separate unchanged reruns after a timeout and a provider error. Automatic extraction was temporarily disabled for unrelated browser fixtures. Live graph generation was tested separately with the worker enabled. TypeScript, ESLint, production build, Ruff, database migration and dependency checks passed.

### Phase 4.3 verification

These were fresh URL-only imports in a separate workspace. Supadata supplied native captions for all three. Total time includes discovery and embeddings, excluding the optional summary.

| Video | Language | Segments | Chunks | Supadata | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| [Demis Hassabis](https://youtu.be/Gfr50f6ZBvo) | en | 3,790 | 87 | 4.491 s | 19.208 s |
| [Agentic AI vs Generative AI](https://youtu.be/jNJH6uD5LQE) | hi | 318 | 27 | 2.701 s | 69.298 s |
| [Machine Learning vs Deep Learning](https://youtu.be/o3bWqPdWJ88) | en | 170 | 17 | 3.048 s | 5.862 s |

The Hindi import recovered from Gemini embedding throttling. All duplicates returned HTTP 409. All three summaries and cached reads returned HTTP 200. Twelve Gemini references matched source excerpts and cue starts, including Hindi-over-English and English-over-Hindi queries. Results cover those runs only.

All 77 backend tests passed with live flags. Seven of nine production Edge workflows passed together. Two chat workflows experienced provider timeouts and passed individually without changes. Both video workflows passed in the full run, including publisher captions, mobile assistance and accessibility checks. Missing captions, exhausted credits and provider errors used test doubles. Migration 009, Ruff, dependency checks, TypeScript, ESLint and the production build passed.

### Historical Phase 4.2 verification before Supadata

| Exact video | URL alone | Authorized JSON | Metadata / preparation / embedding | Total |
| --- | --- | --- | --- | --- |
| [English](https://youtu.be/Gfr50f6ZBvo) | No matched transcript (3.311 s) | 3,790 cues → 87 chunks | 0.336 / 0.534 / 14.242 s | 15.165 s |
| [Hindi](https://youtu.be/jNJH6uD5LQE) | No matched transcript (0.351 s) | 318 cues → 27 chunks | 0.214 / 0.145 / 4.168 s | 4.550 s |

Totals measure individual assisted imports including overhead, excluding export and summary time. Both summaries were saved. A Hindi question over English returned a Hindi answer with a verified cue at 46:59. An English use-case question over Hindi cited 6:21. One comparison request timed out. These examples check retrieval and timestamp alignment. They do not establish a general accuracy rate.

[Processing progress](docs/screenshots/processing.png) · [Comparison](docs/screenshots/education-comparison.png) · [Deeper follow-up](docs/screenshots/education-deeper.png)

All 59 backend tests passed with live checks. All eight Edge workflows passed across runs, including axe checks. Both full runs passed seven of eight due to intermittent provider timeouts at different steps. The final isolated public-source run passed in 34.5 s. The tests permit one explicit UI retry on timeout and still require real answers and citations. Ruff, ESLint, TypeScript, production build, migration and dependency checks passed.

### Earlier verification

Phase 4.1 passed **54 backend tests** and **eight production Edge workflows** with axe checks, including a live video summary and an answer with verified references to all four source types. All 11 prior WAI examples resolved from publisher pages. Three 3Blue1Brown lessons returned 41, 37 and 24 timed groups. Three other public educational videos returned metadata only. These are sampled results. The test did not establish access to YouTube-native automatic captions. A disposable-account test verified a local VTT and retry at 0:29.

A seven-turn local comparison exercise checked expansion, simple language, tabular formatting, examples, brevity and a numbered follow-up. Additional cases covered misspellings and refusal of a question outside the evidence. An earlier prompt-only approach omitted references and tables. The block schema produced clickable evidence and a three-row comparison. A later run hit a Gemini timeout on one turn. Referring to a numbered point can still be ambiguous after shortening or reordering content. These qualitative checks are separate from the factual benchmark below.

The earlier Phase 4 verification passed **51 backend tests** with all live checks enabled and **seven Edge tests** against the production build. Ruff lint and formatting, dependency checks, Alembic schema comparison, TypeScript, ESLint and Next.js build passed. Edge runs axe-core checks including chat at 1440, 820 and 390 CSS pixels. Automated checks have limited coverage. A live Gemini read timeout produced a retryable 504 during one run. The complete rerun passed.

The public WAI article produced three chunks and the video nine. Hybrid search with four selected resources returned all four types. The article's related list ranked the video, PDF and note in that order and excluded an unrelated recipe. The browser verified cached summary display, the website link and a timed YouTube citation. These examples check integration only.

Run the following against a migrated development database. Use a separate test instance without active ingestion. Live checks use provider quota. Omit all three LIVE flags for the offline AI fixtures. The switch test also loads local weights.

```powershell
Set-Location backend
$env:LIVE_GEMINI = "1"
$env:LIVE_MODEL_SWITCH = "1"
$env:LIVE_SOURCES = "1"
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check app tests migrations evaluation
.venv/Scripts/ruff format --check app tests migrations evaluation
.venv/Scripts/python -m pip check
.venv/Scripts/python -m alembic check
.venv/Scripts/python -m evaluation.run
```

From frontend with both services running, run `npm.cmd run lint`, `npm.cmd run typecheck` and `npm.cmd test`. Install Chromium with `npx.cmd playwright install chromium` first or use `$env:BROWSER_CHANNEL="msedge"` for installed Edge. Browser tests create disposable accounts and use Gemini. Set `$env:LIVE_SOURCES="1"` before npm.cmd test to include the public-source workflow. CHAT_SHOTS=1, REFINEMENT_SHOTS=1 and SOURCE_SHOTS=1 refresh the respective captures.

The original Phase 3 factual retrieval benchmark below does not measure summary completeness.

| 20 synthetic questions | Recall@1 | Recall@5 | MRR | Mean retrieval |
| --- | ---: | ---: | ---: | ---: |
| Semantic only | 95% | 100% | 0.975 | 48.25 ms |
| Hybrid | 95% | 100% | 0.975 | 52.36 ms |

Both methods returned the same expected-source ranks. Hybrid retrieval took 4.11 ms longer on average. Each method cited the expected source and included the requested fact on the four questions sampled for answer generation. See [method, timings and limitations](backend/evaluation/README.md) and [raw results](backend/evaluation/results.json).

## Privacy and limitations

- Gemini receives extracted text for remote embedding, and questions, recent context and retrieved excerpts for generation. Original PDFs stay in backend/storage. Back up that directory and the database together. Keep credentials in .env.
- Local embeddings use minishlab/potion-base-8M at 256 dimensions. Generation still requires Gemini. Before switching, stop the API, back up the database, change EMBEDDING_PROVIDER and run `.venv/Scripts/python -m app.reembed` from backend. Startup checks model and dimension compatibility. Rebuilding with Gemini sends affected chunk text to Google.
- Public links are snapshots. Use static, accessible HTML under 2 MB. Script-only pages, blocked sites and paywalls may fail. Never submit secret or signed URLs. Links are stored and may appear in citations. Note body changes invalidate generated summaries.
- PDFs require unlocked readable text. Limits include 300 pages, 100,000 note characters and 500 chunks per resource. Keyword analysis uses English. Ingestion uses in-process tasks with manual retries.
- Quotes are checked against retrieved text. Review the evidence for interpretation errors. Prompt-injection defenses cannot guarantee correctness. Historical answers and quotations survive resource deletion until the conversation is deleted.
- This single-worker MVP uses local files and in-process rate limits. Public deployment needs operational hardening. Provider quotas and network interruptions can delay or stop generation.

## Roadmap

Phases 1 through 6 cover authentication, the knowledge library, interface refinement, hybrid chat, public sources, summaries, related resources and evidence-backed graph exploration. Phase 6 adds controlled memory and cross-resource insights. Phase 7 awaits manual approval. See [progress](TASKS.md) and the [original project specification](PROJECT_SPEC.md).

## Phase 5.1 verification

82 backend tests passed. Four opt-in provider tests were skipped after the daily embedding quota error. All 11 Edge workflows passed against an isolated schema with local embeddings and live Gemini generation. The final routing adjustment passed four graph and interface checks plus a separate real graph inspection. A live Hindi answer cited the expected passage and a missing fact produced no citations. A nine-fact extraction returned six correct relationships. [Paired results](backend/evaluation/README.md#phase-51) show no aggregate Recall@5 improvement. Production npm audit reported four low-severity findings in the math rendering dependency chain.

## Phase 6 verification

The routine suite passed 96 backend tests with five live opt-ins skipped. The separate LIVE_INTELLIGENCE test passed using a disposable account, Gemini embeddings and Flash-Lite. A fresh question in English received a brief French answer citing the correct beacon interval. The controlled sources stated 42 and 60 seconds for the same beacon. Both claims were quoted and marked as a direct contradiction. The initial comparison took 2.35 seconds and a cached request took 15 ms in that run.

All 13 production browser workflows passed across the initial run and one targeted rerun. The browser suite used local embeddings in an isolated schema, mocked draft/report UI data and live generation for existing chat and source workflows. A separate live four-format demo compared 35 excerpts in 4.04 seconds and cited the website, video and note. PDF citation validation was covered by fixtures. These timings are observations, not benchmarks.

### Phase 6.5.2 · Optional chat routing

Run the normal Alembic upgrade to apply revision 015. Gemini remains the default. To allow optional Groq chat, configure the server-side key and limits in [.env.example](.env.example). Confirm free access and provider data terms before use. The cloud control in Chat asks before sharing a single turn, including recent chat and retrieved text. Leave it off to keep generation on Gemini. The answer header shows the actual model. See [results and limitations](backend/evaluation/INTELLIGENCE.md).
