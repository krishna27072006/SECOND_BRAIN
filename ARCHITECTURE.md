# Architecture

Next.js App Router → FastAPI modular monolith → PostgreSQL with pgvector.
The browser uses same-origin /api/v1 requests through a Next.js rewrite.
Server-rendered protected pages forward the session cookie directly to FastAPI.
The API owns authorization and synchronous SQLAlchemy transactions.

Registration creates a user, personal workspace and owner membership atomically.
Alembic manages schema changes. No knowledge data or AI integrations in Phase 1.

## Session and request flow

1. Registration validates the profile and hashes the password with Argon2id. A database uniqueness constraint protects normalized email addresses from concurrent registrations.
2. Login verifies the stored hash. Both routes issue a signed, expiring JWT in a host-only HttpOnly, SameSite=Lax cookie. The browser handles the cookie. JavaScript never reads the token.
3. Next.js checks the profile and workspaces on every dashboard render with caching disabled. FastAPI verifies signature, expiry and session version before querying data. A missing or invalid session redirects to login. Open tabs recheck on visibility changes and once a minute.
4. Logout increments the user's session version and clears the cookie. Any old JWT fails the next protected request.

All unsafe methods require an exact match against APP_ORIGIN. API failures return a detail field. Validation errors omit input values. Health runs a database query. Sync endpoints use FastAPI's worker threads for ORM and hashing work.

## Data model

| Table | Constraints and relationships |
| --- | --- |
| users | UUID primary key, unique email, name, password hash, session version, creation time |
| workspaces | UUID primary key, cascading owner foreign key, name, personal flag, creation time, one personal row per owner via partial unique index |
| workspace_members | Composite user and workspace key, cascading foreign keys, workspace index, role and creation time |

Both list and detail queries require matching ownership and owner membership. Unknown and inaccessible workspace IDs return the same 404. Only registration provisions workspaces. No shared access is enabled.

## Code map

- frontend/src/app contains routes and global theme tokens. The dashboard page reads private data through src/lib/session.ts.
- frontend/src/components contains the reusable shell, auth form, branding and button.
- backend/app/main.py assembles route modules, origin checks, logging and error handlers. dependencies.py resolves the authenticated user.
- backend/app/models.py defines persistence. schemas.py limits the public response fields. Migrations live in backend/migrations/versions.

## Later boundaries

Hybrid retrieval is described under Phase 3. The Phase 5 graph links entities and directed relationships to the original chunks through scoped evidence rows.

## Phase 2 · Knowledge library

The protected /library page and dashboard reuse the same shell and library component. The browser fetches metadata from /api/v1/documents and polls while work is pending. Text previews are rendered as text. Originals are outside the web root. The API resolves the personal workspace from the signed-in user on every operation. It ignores client paths and never returns storage paths or embedding arrays.

| Route relative to /api/v1/documents | Purpose |
| --- | --- |
| GET collection and GET /config | Workspace metadata and safe upload settings |
| POST /upload and POST /notes | Validate, store and schedule ingestion |
| GET /{id} and PATCH /{id} | Preview content, update title, tags or note body |
| POST /{id}/retry and DELETE /{id} | Retry failed jobs or remove resources |

Revision 003 adds documents and document_chunks. The document references its workspace. A unique workspace and SHA-256 digest pair prevents duplicate PDF bytes or trimmed note bodies. Tags are a bounded string array. A PDF path derives from the workspace and document UUIDs. A chunk references its document with cascading deletion and has a unique position per document. Each stores normalized text, a one-based PDF page when applicable, the embedding model ID and a pgvector value.

### Processing lifecycle

1. Commit pending metadata and return HTTP 202. FastAPI runs a synchronous background task in a worker thread.
2. Claim the pending row with a conditional update. Extract the note or PDF pages. Bound extraction, normalize whitespace and split within each page with overlapping word fragments. The token count is approximate.
3. Release database connections during extraction and embedding. Validate vector count, dimensions, finite values and nonzero norms. Serialize chunk writes and check existing model IDs and dimensions before replacement. Commit chunks and completed status together.
4. On failure save a safe error. On startup mark interrupted jobs failed. Retry claims the same document. Editing a note body clears stale chunks and queues new work. Title and tag changes preserve embeddings.

The health endpoint executes a vector distance operation against the Alembic version table. Startup refuses incompatible embeddings. The offline rebuild command locks chunk writes and updates mismatched rows in batches within a single transaction. It retains source text and page references.

## Presentation layer after Phase 2

The dashboard and library share the same authenticated server page and Shell. The sidebar uses the current path and type query parameter to highlight the active collection. Library search and sort stay in client state. Only the sidebar presentation flag is kept on the document during navigation. The profile remains a native dialog.

Shared control colors, theme values and reduced-motion overrides live in frontend/src/app/globals.css. Button variants consume the same colors. Motion handles list changes and toast entry and exit. CSS handles route entrances, navigation, interactive states, skeletons and native dialogs. No backend contracts changed.

## Phase 3 · Retrieval and chat

Revision 004 creates a stored English tsvector on document_chunks, a GIN index, conversations owned by workspaces and messages keyed by conversation and position. Each message stores the selected document IDs. Assistant messages include JSONB citation snapshots and follow-up questions. Removing a conversation cascades to its messages.

| Method and route under /api/v1 | Behavior |
| --- | --- |
| POST /search | Rank authorized passages without generating an answer |
| POST /chat | Accept a question, optional conversation_id and up to 20 document_ids, then stream SSE over fetch |
| GET /conversations | List personal threads ordered by update time |
| GET, PATCH, DELETE /conversations/{id} | Read ordered messages, rename or remove a conversation |
| GET /sources/{id} | Resolve the current chunk, document title and PDF page, or return 404 |

1. FastAPI resolves ownership and membership and validates every selected resource before embedding. An empty selection searches the personal workspace. Empty libraries bypass the provider.
2. The retrieval module embeds the question once. For some follow-ups it prefixes up to 300 characters of the previous question. Completed chunks must match the workspace, optional selection, embedding model and dimension in both rankings.
3. SQL orders up to 16 chunks by cosine distance and separately ranks up to 16 English full-text matches using ts_rank_cd. Each one-based position contributes 1 / (60 + position) to a chunk's score. The top five normally supply up to 4,000 characters each. Explicit multi-document searches reserve a semantic hit per selected resource before filling remaining slots from the fused ranking.
4. The answer service passes untrusted JSON excerpts, a question and up to 18 recent messages (4,800 characters for the last answer, 750 for its question and 300 each for older turns) from the same contiguous scope. It excludes recognizable instruction overrides, grants no tools and requires structured evidence before answer text. Only retrieved IDs with matching contiguous quotes after whitespace normalization can produce cards. Missing evidence yields a fixed response without cards.
5. The client consumes status, delta, done and error events. A no-transform directive limits buffering. The Next.js proxy allows 60 seconds of inactivity so backend timeouts can surface. Generation has a 45-second deadline. An existing thread is locked briefly at save time and its last position rechecked before committing the pair. An error before commit saves neither message. If the connection drops after commit, Retry can recover the saved pair.
6. The protected /chat page loads client code on demand. Markdown omits raw HTML, image requests and active links. Source titles and page numbers come from database rows. Opening a card requests the full passage with a fresh access check. If a document is edited or deleted, the old quote and answer stay in history and the original chunk may become unavailable. Delete the chat to remove the snapshots.

See the [evaluation procedure](backend/evaluation/README.md) and [API schemas](backend/app/schemas.py).

## Phase 3.1 · Document coverage and recovery

The chat route uses question structure, reference words and the preceding question to identify overviews. Follow-ups can reuse overview scope or enrich factual search with the preceding question and answer. Changing source sets cuts off prior context. The standalone search endpoint keeps hybrid ranking.

For explicit selections or a single indexed resource, overview retrieval reads authorized chunk lengths and positions with compatible model metadata. It uses all text up to 24,000 characters including ingestion overlap. Above that size, it spreads up to 36 positions across documents, divides the budget among them and redistributes unused space from short chunks. PostgreSQL returns bounded prefixes in document order. Unselected multi-document libraries use ranked retrieval.

After filtering suspect instructions, the server splits passages into contiguous excerpts of at most 420 characters. The generation schema enumerates their IDs. The server checks normalized substrings and uses the first selected excerpt per chunk for preview. Empty evidence produces a local refusal. Unknown IDs, invalid streams and provider errors yield retryable failures without saving partial exchanges.

Revision 005 adds a nullable unique request_id to messages. The browser generates a UUID per attempted question, thread and selection. Only the user message stores it. Matching completed requests replay after workspace and scope checks. A changed payload conflicts. Reloading discards the in-memory attempt, so inspect history if a reload interrupted delivery.

## Phase 4 · External sources and resource previews

Migration 006 adds document source_url, source_info and summary fields plus nullable chunk seconds. Migration 007 enforces unique source URLs within each workspace. Existing PDF and note vectors remain valid.

1. POST /api/v1/documents/url accepts source_type (website or youtube), url, optional title and tags. Video imports also accept captions_url or transcript. The authenticated route normalizes the link, creates a pending row and schedules the same worker used for PDFs. A failed video can receive a new caption source on retry.
2. The public reader checks HTTP(S), standard ports, credentials and every resolved address at each hop. It connects to a validated IP with the original Host and TLS hostname, requests identity encoding and limits reads to 2,000,000 bytes. It rejects mixed public/private answers, HTTPS downgrades and more than five requests per fetch. It sends no user cookies and runs no page scripts. Production deployments should also restrict outbound traffic at the network layer.
3. Beautiful Soup selects readable article text and metadata. YouTube oEmbed provides metadata when available. For mapped WAI videos the publisher page must identify the same video before the worker follows its caption track. Direct caption links use the same network checks. The service records transcript provenance and groups nearby cues into roughly 25-second passages before normal chunking.
4. A normalized text hash catches duplicate imports before embedding. The worker validates model and dimension, then commits vectors and completion together. Hybrid retrieval and ordered document coverage share the existing workspace filters. Validated excerpts carry the stored article URL or video URL and group start into previews and history. Untimed transcripts have no invented offsets.
5. POST /api/v1/documents/{id}/summary uses up to 24,000 characters of original coverage. The API returns cached results, coalesces work by rejecting overlapping generation with 409 and checks the content hash under lock before saving text and evidence. Changes to note content clear the cache. Only original chunks enter the search index.
6. GET /api/v1/documents/{id}/related ranks mean chunk vectors within the authorized workspace. SQL excludes the selected resource and incompatible or incomplete candidates. The response contains up to three matches at cosine distance 0.45 or less. No external call or graph storage is involved.

## Phase 4.1 · Video discovery and grounded conversation

This revision supersedes the Phase 4 video mapping and Phase 3 chat bounds above. It reuses revision 007. No credentials or model changes are required.

- The worker commits oEmbed metadata before caption processing. An explicit title survives refresh. The thumbnail must use the YouTube image host and match the video ID. The browser loads it without sending a referrer. A caption failure keeps metadata and allows an in-place retry.
- The reader uses publisher listings for WAI and the public GitHub contents API for the 3Blue1Brown archive. Candidate titles help locate a page or folder. An exact ID match gates automatic caption extraction. The shared network controls apply to all requests. User-supplied links and pasted or uploaded transcripts are user assertions about the match. The browser reads local files as text.
- The chat API takes up to 18 contiguous same-selection messages. The latest answer gets up to 3,200 characters and other turns get 360 each. A local style vocabulary and fuzzy matching help select a topical question for retrieval. The model resolves meaning with the original request and bounded history. This uses no extra generative call. Brief, standard and expanded requests target 4, 5 and 8 ranked chunks with the previous multi-document guarantees. Output ceilings of 1,200, 2,600 and 4,600 tokens also depend on evidence length.
- Gemini returns ordered blocks with evidence IDs before each block's text. Server validation produces stable reference numbers per excerpt. Markdown rows, sections and lists share the same stored chat representation. The renderer disables raw HTML, active Markdown links and images, uses untrusted KaTeX with expansion and size limits and creates inline buttons from numbered markers. Cards group exact excerpts by document ID. A preview fetch still requires workspace access.
- For regeneration POST /chat includes regenerate_id (latest assistant message ID), a fresh request_id, conversation_id, original question and original document_ids. The route excludes the replaced pair from prompt history. It checks the thread position and answer ID under the conversation lock, rotates the answer ID and commits in place. The assistant request ID enables replay after a lost acknowledgment. A stale replacement conflicts. The client aborts streams on Stop. Cancellation cannot undo an already committed answer or guarantee provider billing stops.

## Phase 4.2 · Transcript processing and contextual chat

Publisher discovery requires matching video identity. Local JSON and timed text enter the same caption parser. A supplied video ID must match. Track metadata and script detection help identify multilingual content. Migration 008 adds chunk cue offsets for locating validated excerpts. Citation links use whole seconds. Older chunks without offsets retain their original precision.

Video progress lives in document source metadata. Polling survives a reload. Long transcripts use wider groups, up to 90 seconds for over 1,200 cues, and a character budget. The worker commits batches of up to 16 embeddings. Retry reuses a contiguous prefix only for the same document, ordered text, start times, cue offsets, model and dimension. Only completed resources enter retrieval. A temporary 429 gets one delayed retry per batch unless identified as daily quota.

Chat resolves ordinal references from recent structured answers and keeps the latest focus for revisions. Expanded questions can draw on up to ten diversified hits within 24,000 characters. Generation can explain mechanisms and illustrate them with supported examples. Server validation still checks quoted evidence. Adjacent citation controls share compact wrapping and retain separate previews.

## Phase 4.3 · Automatic transcript fallback

The existing background worker claims a pending document once. It loads oEmbed metadata, tries verified publisher discovery, then calls the optional Supadata adapter if discovery or parsing fails. Supplied input, explicit caption links and a document's cached body bypass automatic lookup. Failure can leave the resource in the failed state with an assistance stage. Retry accepts new input on the original authenticated document.

Only the fixed HTTPS endpoint receives the server key. The request uses a canonical YouTube URL, optional language, native mode and structured output. Redirects are disabled. There is a 4 MB response bound, 6 s connection and 45 s read timeout, a 95 s provider budget and up to 18 status polls. Only a connection failure before submission is retried automatically. Responses normalize millisecond offsets and durations to seconds. The existing parser validates chronology, timestamps, language and text before chunking. The original video URL remains the citation target.

Migration 009 adds transcript_requests. A PostgreSQL advisory transaction lock serializes budget checks and reservations. Each record has a UUID, timestamp and nullable document reference. Deletion clears the reference while retaining the attempt. The database-wide rolling count is independent of provider billing. The application spaces calls within the supported single API process. No database connection is held during a provider request.

Successful imports save normalized cues in the workspace document before embedding. Retry reuses this body and compatible embedding batches. No cross-workspace cache is exposed. Interrupted jobs require Retry. A crash between sending and saving a response can still consume a credit. The cooldown limits rapid resubmission. Summaries remain on demand and cached.

## Phase 5 · Evidence-backed knowledge graph

Migration 010 adds `graph_entities`, `graph_relations`, `graph_evidence` and generation status and error fields on documents. Unique keys identify typed, normalized names and directed typed edges per workspace. Composite foreign keys enforce workspace ownership for both endpoints, each evidence subject and its document. A second composite key binds the chunk to that document. Evidence points to exactly one entity or relation. The document and chunk provide titles, canonical URLs and pages. The evidence stores the literal excerpt, video start, mention, extraction model and creation time.

Ingestion queues new completed resources when automatic processing is enabled and a Gemini key is present. One lifespan worker claims queued documents with row locks and SKIP LOCKED. It scores chunks within distributed regions for explicit predicates and fresh terms and uses at most 2,200 characters per sample and 100 spans per extraction. The worker releases the transaction before calling Gemini. Temporary throttling waits 60 seconds, other transient errors wait five, with one retry. Queued work survives restarts. Interrupted extracting and retrying states return to the queue. Existing idle libraries remain untouched.

Strict schema validation limits each response to twelve standalone terms and twelve model-proposed relationships, which can introduce additional endpoints. Names must occur in the chosen server span. Relationship checks require both names, ordered predicate wording and support for the label, with negative and question filters. Canonical keys normalize case and whitespace. Short forms resolve only when initials match a unique written expansion in context. Resource text is untrusted. Suspicious spans are skipped and the server supplies display excerpts. Descriptions are extractive.

Publication locks the current document and checks the content hash and generation state. A workspace advisory lock serializes graph changes. Rebuilding replaces evidence in one transaction. Errors preserve the last successful graph. Note edits invalidate old chunks, and deleting a document cascades its evidence. Unsupported edges and then entities are pruned. Shared evidence remains intact.

### Graph endpoints under /api/v1

| Route | Behavior |
| --- | --- |
| GET /graph | Search q and filter kind, relation, resource, center. Return up to 50 nodes per page plus an optional center and up to twice the page size in edges. |
| GET /graph/entities/{id} and /graph/relationships/{id} | Fetch supported details with ten evidence rows per page. |
| GET /graph/entities/{id}/connections | One-hop neighborhood with optional resource filter. |
| GET /graph/status | Status totals and 50 completed documents per page. |
| POST /graph/generate | Queue missing or failed jobs, optionally for one resource. An explicit rebuild may replace ready results. Use the returned after cursor to continue in batches. |

All routes derive the personal workspace from authenticated membership and ownership. React Flow renders a bounded subgraph with a deterministic spiral, spring relaxation, collision separation and capsule boundary routing. The inspector reuses the resource dialog. Selection, resource filtering and expansion never require downloading the entire graph.

### One-hop retrieval

The chat graph flag defaults on. Document overview requests retain their existing coverage strategy. For other questions, match names and mentions in up to 100 entity records from the first five hybrid passages. Inspect at most 64 scoped relation proofs and 64 neighboring entity proofs. Require additional query overlap, a matching relationship term or two matched endpoints. Rank by overlap and hybrid rank, skip already selected chunks and add at most two. Preserve the first three results and insert at most one new passage before the fourth. The other is appended. The 24,000-character context ceiling is unchanged.

The SQLAlchemy savepoint isolates graph query failures. Empty or irrelevant matches return the original ranking. Only source chunks enter generation. The existing server-owned excerpt and citation verifier retains graph_added for each accepted citation. The chat badge uses those citations, including on replay and reload.

## Phase 5.1 operating details

- Intent and available evidence set generation ceilings of 1,200, 2,600, 4,600 or 6,500 tokens. Contextual searches retain two fused anchors and favor unseen facets, fresh evidence and different resources. Selected documents retain reserved passages. Generation stops on explicit provider truncation. Saved quotes still come from verified source spans.
- Migration 011 stores one content-free reservation per attempted SDK call. A PostgreSQL advisory lock serializes the rolling minute and Pacific-day check across workers sharing the database. Records expire on activity after two days. Each batch contains at most 16 independent inputs. Count each input against RPM/RPD and conservatively estimate embedding tokens from prefixed UTF-8 bytes with headroom. These estimates and logged generation usage serve different purposes. Provider rejection can occur earlier. The gateway retries transient 5xx failures twice with exponential jitter before returning a stream. No partial stream is replayed. Graph jobs also have one outer job retry. Quota handling distinguishes daily limits from brief throttling.
- In-memory caches are partitioned by workspace, mode, model, dimension and SHA-256 digest. There are 32 lock stripes with 64 entries each. Idle expiration is ten minutes for queries and one hour for chunks. Cold document misses check exact workspace text and compatible vectors in PostgreSQL. Edits invalidate old chunks. The worker commits each bounded batch and validates positions, content, page or timestamp, cue metadata and profile before resuming. Only complete documents are available for retrieval.
- Migration 012 seeds graph coverage from existing evidence and tracks sampled chunk IDs separately from successful edges. Earlier samples without any evidence may be processed again. POST /graph/generate with resource and enrich=true samples unseen chunks while preserving existing evidence. Rebuild replaces the sample. GET /graph?connected=true checks for scoped links before pagination. Explicitly selected resources still constrain both ends of a traversal. Matching normalizes common punctuation, scores direct proofs, overlap and resource novelty, and logs counts without queries.

## Phase 5.2 graph reliability

Publication and the maintenance command share a workspace advisory lock. Reconciliation reads derived entities, links and proofs together. It groups compatible technical types by normalized spelling, pairs conservative English plurals with an existing singular and accepts uppercase aliases with one written expansion in stored proofs. Product codes may cross tool and technology types. The canonical row keeps its ID. Source mentions remain searchable. Proofs move before duplicate rows are removed. A rejected dependency from an illustrative list survives as mention evidence. Old links to retired derived IDs may require reopening the graph.

Relationship cues now receive priority when the sentence allowance is exhausted. Exact clauses between extracted terms can supply additional candidates up to 16 accepted links total, with the same span checks. Explicit passive wording reverses supported predicate directions. Language heuristics can miss valid claims, especially across sentences or languages.

The server walks filtered adjacency breadth-first from high-degree vertices and orders components by size. The client receives paged nodes, bounded edges and separate totals. This uses memory proportional to the eligible graph on the server. Large components can span pages. Alternative curved label positions avoid occupied label and node areas where possible. Dense graphs can still have crossings.

For local diagnosis enable DEBUG on app.graph.expand and app.routers.chat. Candidate decisions and saved citation IDs can be compared without logging passage bodies. IDs should remain private. The ordinary API and UI still mark only cited graph additions.

## Phase 6 · Personal context

Revision 013 adds memories and a user retrieval switch. GET and POST /api/v1/memories list or create records. PUT and DELETE /memories/{id} require membership in the authenticated user's personal workspace and matching user ID. Updates require the current version. Normalized text digests prevent exact duplicates. Indexing happens before publication and category-only edits keep their vector. The chat save path writes the conversation pair and memory together. A conversation reference becomes null if the thread is deleted. Removing the memory does not erase a chat transcript.

POST /memories/suggest accepts only a supplied draft and returns a checked substring. Rejecting discards it in the client. Approval submits an explicit creation. No background mining occurs. PUT /memories/settings toggles retrieval. Memory commands and confirmations are omitted from prompt history. At most two recent preferences and semantically matched other records fill three slots of 400 characters each. Only matching profiles and dimensions qualify. The rewritten query normally hits the existing query cache. Personal context is separate untrusted data and cannot supply a verified citation. An empty library still produces insufficient evidence.

## Phase 6 · Insights

Revision 014 stores source-versioned JSON reports in PostgreSQL. POST /api/v1/insights validates two to six distinct completed documents. GET returns recent owner-scoped reports. Selected coverage uses the existing character limit. Cosine similarity across sampled sources, citation IDs from cached summaries and graph proof locations prioritize original excerpts. Generated summaries, memories and graph predicates do not serve as evidence. A single structured generation uses the existing model, timeout and reservation gateway. The server verifies excerpt IDs, requires two distinct document IDs for cross-source findings, and supplies location metadata. Gap and exploration items still need citations.

Conflict validation requires two distinct sources and contiguous claims at sentence boundaries. Dates, differing conditions and uncertain scope limit classification. The strongest label requires matching numeric sentence patterns with one changed value or an explicit polarity difference. The UI always shows both sides and their context. Interpretation remains model-generated and requires inspection.

The cache key combines report format, model and sorted document identities, titles and content hashes. Concurrent identical generation is guarded in-process. The API rechecks versions under row locks before committing. Source mutation and deletion remove affected reports in the same transaction. Graph-only enrichment and later summary availability do not invalidate original text. No scheduled reports run.

## Phase 6.5.1 · Offline scoring and opt-in generation

The [generation benchmark](backend/evaluation/BENCHMARK.md) is an isolated Python CLI. It selects an allowlisted vendor and model, uses that vendor's key from the ignored root .env, sends only synthetic fixture fields to a fixed HTTPS origin and stores final output, timing, reported tokens and checks. No application routes, document access, graph updates, UI settings or model substitutions. The normal provider continues using its existing Gemini gateway and embedding profile.

The adapter accepts a streaming callback or a complete response. It excludes separate thinking parts, classifies failures without logging response bodies, enforces request spacing and an attempt cap, and stops on rate errors. Non-streaming transport failures can retry once when requested. Live comparisons disable retries. The CLI validates a common answer and source schema. Local budgets are per process. The operator must check account headroom and stop across candidates after persistent failures. Offline replay uses saved JSON with no credentials.

## Phase 6.5.2 · Scoped generation

Migration 015 adds nullable messages.generated_by. History, SSE completion and idempotent replay expose this server-assigned label. Existing turns have no inferred model. The chat client resets the Groq flag on submission and conversation change. The user must acknowledge sharing their question, previously visible chat history and retrieved excerpts on each send. Requests with personal_context are excluded even with consent. Previous visible answers could reflect earlier preferences.

The chat router uses depth, intent and continuation flags. Default, structured, memory-bearing and unapproved requests use the original Gemini path. Explicitly permitted routes try the configured Groq model when it fits the budget. PostgreSQL reserves estimated tokens and requests by model under the existing advisory lock. Configuration ceilings are local safeguards, not live account balances. Two failures open a process-local 90 second circuit. A remote rate error opens it for five minutes. Groq has one bounded attempt and buffers through validation. Gemini is the final option. Unconstrained Gemini chat streams completed evidence-checked blocks. Constrained turns can wait for one optional Gemini revision under the normal budget, before emitting text. No additional revision follows Groq fallback. No routing of private content to NVIDIA.

For targeted queries the existing rewrite now recognizes former/latter references. Up to three explicit clauses use a shared query embedding batch. Per-clause semantic and keyword ranks are fused and each leading candidate gets priority within the existing context size. Selected document reservations and graph scope remain in force. Complex results drop identical same-document passages and may include the next scoped chunk for an unfinished lead passage. Brief and standard context caps are 8K and 16K characters, with 24K for deeper, decomposed or multi-selected requests. No separate cross-encoder.

See [evaluation](backend/evaluation/INTELLIGENCE.md) for what the citation checks can establish.
