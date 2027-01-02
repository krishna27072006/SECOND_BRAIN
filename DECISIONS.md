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

## Phase 4 decisions

- **Read public snapshots.** Use anonymous bounded HTTP requests and parse static HTML. Recheck each redirect and pin the validated address through connection setup to reduce DNS rebinding risk. Keep the original normalized link for verification. No scheduled crawling, login automation or paywall bypass.
- **Prefer permissioned transcripts.** [YouTube caption downloads](https://developers.google.com/youtube/v3/docs/captions/download) require permission to edit the video. Automatic discovery covers 11 explicitly mapped [W3C WAI videos](https://www.w3.org/WAI/perspective-videos/) including the separate [standards overview](https://www.w3.org/WAI/videos/standards-and-benefits/). Other videos require a supplied public caption link or an authorized transcript. This avoids paid speech recognition and extra credentials. Users must check that supplied captions match the video.
- **Generate once on demand.** Opening previews should spend no generation quota. Store a labeled Gemini summary with checked source excerpts alongside the resource. Long documents use sampled coverage, so readers should verify details in the original. The in-flight guard assumes a single worker.
- **Rank related documents in SQL.** Reuse compatible embeddings. The similarity cutoff of 0.55 is a heuristic. Averaging can hide small shared topics and cost grows with workspace size. The live WAI example is a smoke test and does not establish general ranking quality.

## Phase 4.1 decisions

- Save video metadata independently. Use publisher catalogs with identity verification instead of individual video mappings. [youtube-transcript-api](https://pypi.org/project/youtube-transcript-api/) supports manual and automatic captions through an undocumented interface. We rejected that dependency because of reliability and [YouTube automated access restrictions](https://www.youtube.com/static?template=terms). The [official download API](https://developers.google.com/youtube/v3/docs/captions/download) requires edit permission. Preserve supplied captions and avoid login workarounds. Missing publisher coverage is distinct from proof that a video has no captions.
- Keep the existing Gemini model. Prompt changes alone produced inconsistent table layouts and missing references during the first live run. Return structured blocks and let the server format verified references. Check every excerpt, even if the same source supports multiple blocks. Evidence provenance does not prove the correctness of every interpretation.
- Use one mutable latest answer with stale-write protection. No parallel branches or message version archive. Reuse the saved request identity for retries. Changing source selection cuts off older context. Typo and style matching provide English retrieval hints and can still miss uncommon references.

## Phase 4.2 · Publisher coverage and evidence

Independent success with [youtube-transcript-api](https://pypi.org/project/youtube-transcript-api/) demonstrates technical availability via an undocumented interface. It does not establish permission to integrate automated access under [YouTube's terms](https://www.youtube.com/static?template=terms). The [official download endpoint](https://developers.google.com/youtube/v3/docs/captions/download) requires video edit permission. We use publisher-provided tracks and authorized imports. No native YouTube caption client, cookies, proxies or extra API credentials were added.

Preserve cue times and original language through embedding. Detect language locally when metadata is absent and keep unknown caption provenance unknown. Detection can be unreliable for short or mixed-language text. Keep user exports out of source control.

A long publisher import encountered a provider failure after 96 of 227 chunks. Save compatible batches so retry need not repeat them. A simulated interruption verifies reuse. Completion of that entire episode remains unverified. Relax answer length and format guidance while preserving bounded context, validated excerpts and refusal on insufficient evidence.

## Phase 4.3 · Use a documented native-caption provider

- Rechecked the [library disclaimer](https://github.com/jdepoix/youtube-transcript-api#disclaimer) and [YouTube access terms](https://www.youtube.com/static?template=terms). The library uses an undocumented web-client interface. This project has no prior written permission for automated access under those terms. Keep direct integration disabled.
- After publisher discovery use the optional [Supadata transcript endpoint](https://docs.supadata.ai/get-transcript) with mode=native and text=false. Keep the key in backend settings. No generated transcription, translation, upgrades, proxy rotation or alternative paid provider. Tactiq is an external link opened manually.
- [Published pricing](https://supadata.ai/pricing) lists 100 free credits monthly and one request per second. Default to 90 initial attempts in 31 days. Account-wide usage outside this installation is unknown. Explicit input and cached transcripts avoid the call. Limit automatic retries to failed connections and poll an existing job ID when returned.
- Prefer a document-local cache over sharing transcript text between workspaces. Use the returned language and avoid speculative calls for alternative languages. Untimed input retains video-level citations.

## Phase 5 · Conservative graph expansion

- Reuse PostgreSQL, Gemini, the single API process and existing chunk metadata. Persist job stages on documents, so a graph error is independent of resource readiness. Limit sampled chunks and batch size and require confirmation for a rebuild.
- Keep canonical identity scoped to workspace, normalized spelling and type. For example, Machine Learning (ML) can resolve ML in the same context. An ambiguous ML alone does not establish the expansion. Type differences and plurals can leave separate nodes. This is preferable to merging unrelated homonyms by vector similarity.
- Use source snippets as descriptions. A model can misinterpret an excerpt even when the literal predicate is present. Always inspect the original. The graph is a retrieval hint and cannot supply independent proof.
- Keep one hop optional and enable the indicator only for verified citations from additional passages. Preserve the measured results even when latency increases or the evidence set stays unchanged.
- Defer optional 3D to Phase 8. A WebGL view would add a second layout and picking system, mobile performance constraints and a separate keyboard-accessibility path. The bounded 2D view already supports exploration, source inspection and keyboard-accessible lists.

## Phase 5.1

- Keep Flash-Lite configurable and avoid automatic model switching. Flash 3.6 did not complete the full paired run. Fixed-evidence comparisons separate prompt behavior from retrieval. Exact quotations cannot prove every inference.
- Use the existing database for project-local quotas and durable processing state. Cache only bounded vectors and digests in memory. A deleted resource cannot be returned through this cache. Reuse requires identical input in the same workspace and profile.
- Replace uniform graph sampling with region coverage and explicit incremental passes. Preserve evidence constraints when sources are sparse. A new graph pass needs generation quota only. No graph-wide automatic backfill or 3D renderer.
- Arctic Silver supersedes the emerald accent. Semantic colors indicate success, pending work and errors. React Flow uses a bounded layout computed once per view, with no continuously ticking simulation.

## Phase 5.2

- Normalize only compatible categories, explicit unique initialisms and observed regular singular/plural pairs. Avoid similarity-only joins. A shared spelling can still have more than one meaning, and contradictory later alias definitions require review.
- Prefer fewer supported links over speculative product dependency claims. Retain original proof text and locations during reconciliation. No full regeneration or vector migration.
- Keep hybrid anchors, traverse at most one hop, and compare five passage slots in each benchmark arm. Measure whether the model actually cited additions separately.
- Reserve numbering for an explicit format or steps. A broad follow-up must preserve the subjects of the prior comparison. Preserve qualifying terms and distinguish examples from general requirements.

## Phase 6

- Use explicit commands and manual entries. AI draft suggestions are ephemeral until approval. The origin describes the saving action. Keep chat history and the memory lifecycle separate.
- Reuse PostgreSQL, pgvector and existing quota policies. Do not rebuild document embeddings. A model switch skips incompatible memory records until their content is edited or recreated.
- Keep synthesis and conflict assessment in one bounded call. Cache by selected source version and display server-owned citations. Label ambiguous claims conservatively and leave adjudication to the reader.
- Preserve Phase 5.2 limitations for Phase 7 review. Sparse validated links, ambiguous aliases, dense layout crossings, uneven generation formats and the measured cost of graph traversal remain open. The previous equal-budget run found no aggregate graph recall gain.

## Phase 6.5.1 · Keep model experiments out of production

Compare synthetic generation with fixed evidence first. Keep the current Gemini chat model, Gemini Embedding 2, existing caches, graph and Arctic Silver UI. A development endpoint, a five-case lead or a lower median latency cannot justify production routing. No production entitlement assumed for NVIDIA. Preserve failed requests separately and report exact-source matching separately from claim support. Defer routing and model changes until review.

For a future approved checkpoint prioritize evidence and instruction diagnostics, then test task-specific prompt changes on identical excerpts with long-context controls. Measure citation entailment, missed evidence and graph rejection reasons separately. Test a classifier only if it beats simple rules on held-out inputs including abstentions and latency. See the [comparison and limitations](backend/evaluation/BENCHMARK.md).

## Phase 6.5.2 · Keep routing optional and measure coverage at fixed cutoffs

Keep Flash-Lite as default. Qwen completed all three controlled prompts with lower median latency, making it eligible for per-send opt-in. The smaller OSS model did not meet the block schema. Leave NVIDIA development-only. No demonstrated classification benefit warrants a Decision 2 request. Keep deterministic task selection and existing retrieval infrastructure. Paired top-two coverage justified decomposition for explicit multi-part prompts only. Top-five coverage did not improve, so defer another reranker. Use source-specific checks and disclose that lexical validation is incomplete. Preserve raw draft errors alongside corrected replays.
