# Phase 1 decisions

- Keep a modular FastAPI app and synchronous SQLAlchemy sessions. Each request has a clear transaction boundary. Blocking work stays in sync handlers.
- Use Next.js rewrites to keep browser requests same-origin. The API checks the Origin header for CSRF and uses an HttpOnly cookie. This requires an explicit browser origin in each environment.
- Use one revocation counter per account. Logout immediately invalidates copied tokens across devices. Device-specific sign-out would require separate session records.
- Store ownership and membership together to allow later sharing. Owner checks remain mandatory for all current workspace reads.
- Keep pgvector in a separate migration. This permits auth testing on a plain PostgreSQL installation. Downgrading preserves a possibly pre-existing extension.
- Limit login and registration attempts in process by peer address. Requests through the same Next.js proxy share a quota. Before public deployment, configure a trusted proxy boundary and shared limits for multiple workers.
- The original dashboard used a landscape banner and disabled future links. The frontend refinement below replaces both.

## Phase 2 decisions

- Use the existing Ubuntu WSL 2 installation with signed Ubuntu PostgreSQL and pgvector packages in the user home. This preserves the original Windows cluster and avoids requiring Docker Desktop. These extracted packages require manual updates.
- Prefer Gemini for embeddings. An explicit local fallback keeps text on the server. Silent failover would mix unrelated vector spaces. Use one model and dimension per database and verify them before ingestion writes. An unconstrained pgvector column supports a deliberate atomic provider change.
- Use FastAPI background tasks with PostgreSQL job state. This supports a single local API process. It is an in-process worker with manual retry after interruption. No durable distributed queue is provided.
- Derive PDF paths from server-generated UUIDs and serialize PyMuPDF calls. Filesystem operations and database commits cannot form a single transaction. Keep backups together. The local service is intended for development.
- Keep bounded tags on documents. No separate tag administration is needed. Title and tag filtering happens on the client. This suits a small personal library. A larger collection would benefit from server pagination.

## Frontend refinement before Phase 3

- Supersede the original champagne palette with charcoal and emerald per the design review. Reserve the name canvas for the page background. Calling this color base also generated a near-black Tailwind text-base utility that conflicted with the font size. Set control foreground, caret, placeholder and browser autofill colors centrally.
- Move personal workspace metadata into the existing profile dialog. Use the dashboard for real actions and recent content. Keep only implemented destinations in navigation.
- Use the browser’s native modal focus handling, restore focus to the resource opener on close and remove the outgoing mobile drawer from keyboard interaction when opening settings. Reduce or remove transitions for users who request less motion.


## Phase 3 decisions

- Keep both rankings in PostgreSQL. Exact pgvector cosine search suits a small library. English full-text matching adds a lexical signal and RRF combines unequal score scales without tuning score weights. The [initial evaluation](backend/evaluation/README.md) found identical source ranks. Test larger, more varied collections before adding ranking complexity.
- Choose configurable Gemini Flash-Lite with minimal thinking, capped output, bounded evidence and recent messages. Generate follow-ups in the same call. Use the async SDK with timeouts, safe error events and explicit user retries to limit quota consumption. The local fallback applies only to embeddings.
- Stream structured evidence first and verify the quote against the retrieved text before displaying answer deltas. This introduces initial latency. Quotation checks establish provenance but cannot prove every generated claim. Users can inspect the full evidence and its page.
- Use POST with a fetch stream for session cookies, JSON request bodies and cancellation. Disable transformation of event streams because compression buffered short responses in the first browser run. Save complete exchanges together. Preserve historical quotes when the library changes and make their retention explicit.
- Keep single-user workspaces, local storage and one API worker for this MVP. Website ingestion, transcripts, summaries and graph features remain future work.

## Phase 3.1 decisions

- Generic overview requests contain little topical information. Use bounded document coverage for selected summaries and hybrid search for targeted questions. English intent patterns avoid another model call but can miss unusual phrasing. Sampled overviews may omit details.
- Let Gemini choose excerpt IDs and derive the quotation from the supplied source. Previously, an inexact model-written quotation could invalidate the entire answer and appear as missing evidence. Preserve validation and distinguish unknown IDs from an empty evidence list.
- Preserve failed drafts in React. Store an optional request ID in PostgreSQL to recover completed exchanges after a disconnect. Retrying an upstream failure may consume provider quota. No private draft is stored in browser storage.
- Earlier factual fixtures did not exercise broad requests, long PDF coverage or quotation drift. Maintain synthetic regressions in Git and verify private documents separately.
