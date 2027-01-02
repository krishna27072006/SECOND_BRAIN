# SecondBrain progress

**Current milestone** — Phase 5 implemented. Manual graph review is next. Later phases require explicit approval.

## Phase 2 · Knowledge library

Complete.

## Completed

- [x] Preserve the existing accounts, memberships, workspaces and design system.
- [x] Back up the Phase 1 database and restore it to PostgreSQL 18.7 with pgvector 0.8.1 under Ubuntu WSL 2. Verify matching rows, revision 002 and the live vector health check before Phase 2.
- [x] Apply migration 003 for documents and document_chunks.
- [x] Implement workspace-scoped PDF uploads, note creation and editing, protected storage, tags, previews, filters, title and tag search, duplicate detection and deletion.
- [x] Add page-aware extraction, overlapping chunks, model-aware embeddings, background processing, recovery and retries.
- [x] Add the protected library and recent resources to the existing shell.
- [x] Verify real Gemini connectivity, storage and provider changes. Finish documentation.

## Verification

- The backend loaded the key privately. Google returned model metadata and two distinct 768-dimensional outputs for gemini-embedding-2. The existing database had no embeddings to regenerate. The compatibility command rebuilt zero rows.
- 12 pytest tests passed including a live two-page synthetic PDF with distinct vectors verified in PostgreSQL. A separate temporary table verified real 256-dimensional local to 768-dimensional Gemini conversion and a zero-change second run.
- Three Playwright tests passed in Edge using the production build and running API. Coverage includes authentication, session expiry, error handling, Gemini-backed notes and PDFs, edits, filtering, previews and mobile deletion.
- Ruff, pip check, Alembic check, ESLint, TypeScript and Next.js production build passed. Health through the frontend proxy returned ok.
- The active web app runs at http://localhost:3000, the API on loopback port 8001 and the WSL database on loopback port 5434. See README for restart instructions.

## Limits and next steps

- This is a single-process local application. Failed or interrupted work requires manual retry. Gemini availability and quota affect processing. Switching providers is an explicit maintenance action.
- Docker Desktop is optional and unavailable here. Compose was not run. The native PostgreSQL and pgvector stack was tested in the actual application.
- Keep the ignored .env, backend/storage, .test-backup and WSL data private. The original .test-pg is a Phase 1 snapshot only. Browser tests leave disposable example.com accounts.


## UI refinement before Phase 3

Complete and approved. The API, database, authentication protocol and ingestion pipeline are unchanged.

- Replaced the original gold treatment with shared charcoal and emerald tokens. Corrected registration, login, search and resource field colors, including autofill and disabled states.
- Replaced the oversized dashboard banner with direct upload and note actions. Added a collapsible sidebar, collection links, mobile navigation, library sorting, keyboard search and compact account details.
- Added reduced-motion-aware feedback, list transitions, dialog animations, loading skeletons, toasts and error recovery.
- Verified the production build, TypeScript, ESLint and all five Edge Playwright tests. The backend regression run passed 10 tests and skipped two optional live-provider checks. The browser library test used the running Gemini-backed API.
- Checked widths of 1366, 820, 390 and 320 CSS pixels. Verified native Chromium autofill with synthetic data, field contrast, Escape, focus restoration, sidebar transitions and reduced motion. Corrected accessible names and rechecked the affected views with axe-core. This was automated browser coverage, not a full accessibility certification or physical device test.
- Saved [20 screenshots](docs/screenshots/README.md). The production frontend and backend are running and the proxied database health check returned ok.


## Phase 3 · AI Chat and hybrid retrieval

- [x] Review all project documents and verify the two opt-in live checks. All 12 baseline backend tests passed.
- [x] Add PostgreSQL search and conversation storage.
- [x] Implement source-validated streaming answers and chat UI.
- [x] Compare retrieval modes, run end-to-end checks and capture screenshots.
- [x] Update documentation and stop before Phase 4.

### Verification record

- The two earlier skips were quota-consuming live checks for Gemini PDF ingestion and local-to-Gemini rebuilding. Both passed in the 12-test baseline. The final suite includes a third live check for grounded answers and missing evidence. All 20 tests passed with both opt-in flags enabled.
- Migration 004 was applied to PostgreSQL with pgvector through WSL 2. Alembic, pip check, Ruff lint and formatting passed. Docker Compose remains untested.
- Fixed an empty-response TypeScript error, prevented stream buffering and allowed the API time to report provider timeouts. Production build, TypeScript and ESLint passed.
- All six Playwright tests passed in Edge. A synthetic PDF and note produced a live Gemini answer with a page 2 citation and a note citation. Verified status updates, previews, persistence across reloads, history, renaming, selection, insufficient evidence and deletion. Mock streams cover error recovery and Markdown. The clipboard is isolated in the test.
- Automated axe-core checks passed for the chat start, response and preview states and tablet and mobile answers. See the [gallery](docs/screenshots/README.md). Physical devices and manual screen-reader testing remain unverified.
- The [20-question evaluation](backend/evaluation/README.md) found tied rankings and higher mean retrieval latency for hybrid. Only four questions per mode were assessed for generation.
- Phase 4 was outside the Phase 3 milestone.

### Restarting the verified WSL installation

The verified environment uses a user-owned PostgreSQL installation on port 5434. Only for that layout, if the database is stopped, start it from a separate PowerShell terminal and leave it open.

```powershell
wsl -d Ubuntu --exec bash -lc 'cd ~/secondbrain-pg && export LD_LIBRARY_PATH=$PWD/usr/lib/x86_64-linux-gnu && exec ./usr/lib/postgresql/18/bin/postgres -D data -p 5434 -h 127.0.0.1 -k "$PWD"'
```

Use the API and web launch commands in [README](README.md) with the existing configuration. Skip provisioning and virtual environment creation when restarting.

## Phase 3.1 · Chat reliability

- [x] Reproduced a false insufficient-evidence response for a real selected PDF. Separate provider errors also occurred.
- [x] Added bounded coverage, follow-up routing, multi-document representation, server-owned excerpt citations and retry protection via migration 005.
- [x] Verified a live summary and follow-up in the production browser with the original selection. Opened a later-page preview and compared all saved quotations and pages with the original chunks. Kept private data out of Git.
- [x] Passed 34 pytest tests with live checks enabled, six Edge tests including axe-core and retry assertions, Ruff lint and formatting, dependency checks, Alembic check, TypeScript, ESLint and the production build.
- [x] Covered short and long PDFs, notes, multiple selections, blank resources, missing evidence, invalid IDs, timeouts, simulated throttling and duplicate submissions. Provider latency remains variable.

## Phase 4 - Additional knowledge sources

- [x] Review requirements, services, Git state and caption availability.
- [x] Extend ingestion, metadata, chat citations, cached summaries and related previews.
- [x] Verify public article and publisher captions with Gemini, mixed retrieval, URL and timestamp citations, cache invalidation, isolation, retries and duplicate handling.
- [x] Pass 51 backend and seven Edge tests, axe checks, lint, type checks, schema checks and production build. Capture desktop and phone previews.
- [x] Document the 11-video automatic caption mapping and the supplied caption or transcript workflow for other videos.

## Phase 4.1 · Video imports and conversational answers

- [x] Reproduce metadata loss, save metadata before caption extraction and verify the existing failed resource can be retried in place. The requested video has no matching publisher source. It still needs an authorized transcript.
- [x] Replace video ID mappings with publisher catalog lookup. Preserve all eleven WAI examples and verify three additional 3Blue1Brown lessons. Add local file input alongside pasted text and linked captions.
- [x] Verify scoped context, adaptive retrieval and output bounds, structured evidence blocks and grouped citation controls. Preserve summary caches and original vector profiles.
- [x] Run 54 backend tests with live Gemini, a four-source answer and video summary. Check dependency compatibility, migration state, Ruff, production build, lint and types.
- [x] Evaluate the seven-turn comparison, misspellings and an out-of-scope question on existing material without publishing private data. Follow-up depth and citation support improved. An additional run hit a provider timeout. Monitor numbered references and style variability in future testing.
- [x] Record implementation and verification milestones in [PROGRESS.md](PROGRESS.md).
- [x] Pass all eight production Edge workflows including axe checks, inline previews, grouped evidence, stop, retry, regeneration and reload. Verify file-assisted retry separately in a disposable workspace.

## Phase 4.2 · Multilingual ingestion and educational answers

- [x] Verify publisher tracks, language preferences, JSON recovery, progress after reload and cue-level citations.
- [x] Verify both authorized exports with real embeddings, summaries and cross-language chat. Preserve the ignore rule.
- [x] Test compatible batch resume, contextual follow-ups, explanations and compact inline controls.
- [x] Run live backend and browser checks, inspect screenshots and document timing and provider failures.
- [x] Resolved in Phase 4.3 with optional Supadata native captions.

## Phase 4.3 · Final transcript reliability

- [x] Preserve publisher priority and explicit input. Verify optional native Supadata captions, secret configuration, usage controls and migration 009.
- [x] Import the three requested URLs with no supplied transcripts. Verify duplicates, summaries, cross-language answers and timestamp citations.
- [x] Exercise malformed captions, timeouts, absent credentials, exhausted allowance, cache recovery and workspace boundaries. Empty caption responses are simulated.
- [x] Verify mobile Tactiq and original-video links, paste, retry, upload and untimed notices. Keep Phase 5 pending approval.

## Phase 5 · Knowledge graph and graph-enhanced retrieval

- [x] Migrate evidence-backed entities and relations, validate structured extraction and resolve context-supported aliases.
- [x] Add scoped graph, status, search, evidence and neighborhood endpoints. Verify job recovery, retries, shared evidence, deletion and note edits.
- [x] Add React Flow, Dagre layout, filtering, source previews and responsive inspector.
- [x] Integrate optional one-hop retrieval and citation-based indication. Preserve the original 12-case comparison and publish the separate six-fact diagnostic.
- [x] Verify a live PDF, note, WAI website and video graph. Defer optional 3D until Phase 8.
- Await manual review. No follow-on phase has been started.

## Phase 5.1 completed

- [x] A · Compare three Gemini configurations on common evidence and refine adaptive answers and follow-ups.
- [x] B · Scope reusable vectors, persist batch progress and share conservative PostgreSQL rate controls.
- [x] C · Improve evidence sampling, support enrichment, add connected filtering and organic navigation, and compare equal retrieval budgets.
- [x] D · Apply Arctic Silver, validate production browser workflows and refresh screenshots.

Open verification limits include daily Gemini embedding quota, project-specific limits behind sign-in and four low-severity npm findings. No model migration or Phase 6 work.

## Phase 5.2 completed

- [x] A · Reconcile derived graph identities and proof records, improve evidence selection and predicate checks.
- [x] B · Group neighborhoods, report totals, route labels, replace native confirmation, trace expansion and citations.
- [x] C · Refine explanations and multi-topic follow-ups with paired live checks.
- [x] D · Verify backend, browser, production build, dependencies and documentation. See PROGRESS.md for release status.

The equal-budget benchmark showed no recall improvement. Manual review is next. Phase 6 remains unstarted.

## Phase 6 · Memory and intelligence

- [x] A · Explicit memory, cross-chat retrieval, user controls, profile compatibility, isolation and refusal on failed writes.
- [x] B · Search, category filters, editing, deletion, suggestion approval and retrieval switch.
- [x] C · On-demand multi-resource synthesis, cached history and original source previews.
- [x] D · Verified paired claims, direct, contextual and uncertain classifications.
- [x] E · Production checks and targeted live verification. Publication recorded in PROGRESS.md.

Pending manual approval for Phase 7. Retain Phase 5.2 follow-ups on sparse extraction, ambiguous normalization, edge crossings, generation variability and graph latency. Further evaluation should check semantic entailment, conflicting contexts and recall beyond the sampled passages.

## Phase 6.5.1 · Generation benchmark

- [x] Verify catalogs, isolate development transport and freeze 30 synthetic cases.
- [x] Record five completed screens, four first-call timeouts and two matched 12-case runs. Review [scores, responses and limits](backend/evaluation/BENCHMARK.md).
- [x] Trace preference inclusion, Model X sampling and conservative validation with rollback tests. Run backend regression and replay.
- [x] Benchmark reviewed and Phase 6.5.2 approved.

## Phase 6.5.2 · Advanced chat and retrieval

- [x] Compare real providers on longer prompts, preserve opt-in controls and Gemini defaults.
- [x] Implement bounded decomposition, context selection, scoped citations, instruction checks and response provenance.
- [x] Compare 33 local retrieval cases, replay saved drafts and test combined evidence. [Findings and limits](backend/evaluation/INTELLIGENCE.md).
- [x] Verify migration 015, backend tests, production build, lint, TypeScript, Edge and accessibility. Review before any further phase.
