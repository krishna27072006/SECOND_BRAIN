# Phase 6.5.2 · Answer quality and retrieval

[Original screen](BENCHMARK.md) · [Questions and context](production.py) · [All responses and timings](production/)

## Comparison design

The original five-case screen scored Ultra 88, Lite 85, OSS 20B 81.4, Qwen 79 and OSS 120B 70. Its simple JSON task and scores cannot be compared directly with production blocks. At checkpoint 2317ff1 the production harness captured the existing prompt with 14 fixed synthetic excerpts, including six distractor/background passages, the same history and preference and a serialized JSON schema appended for all vendors. The three cases cover Transformer variants, a follow-up on stale retrieval and token weighting, and a cross-document fee example. The transport uses temperature 0.2, a common 1,024 output cap and a 60 s timeout. These settings differ from interactive Gemini streaming. One observation per task.

| Run | Completed drafts | Median seconds | Reported tokens |
|---|---:|---:|---:|
| Original Gemini 3.1 Flash-Lite |3/3|2.139|7915|
| Original Groq Qwen 3.8 27B |3/3|1.640|8375|
| Revised Gemini, fixed context |3/3|2.513|8993|
| Revised Qwen, fixed context |3/3|1.837|9232|
| Revised Gemini with cached top five |3/3|2.400|6751|

GPT-OSS 20B returned malformed application structure (1.48 s, 2848 tokens). Nemotron Ultra, Qwen4 and 3.6 Flash returned incomplete output at 15.17, 14.34 and 29.04 seconds. No second attempts. Automatic approval review rejected standalone Helium, Kimi and GLM retests because of earlier timeouts. Their original results remain unresolved. No Decision 2 call. 19 generation attempts across these experiments, 44,114 reported total tokens across 16 responses with usage, no counts available for three incomplete responses. Isolated Edge tests reserved another 12 Gemini calls. No paid access or new document embedding calls against Gemini.

## Paired retrieval

From backend, use `.venv/Scripts/python -m evaluation.scoped before` at the baseline retrieval revision with the same harness and `after` on current code in a disposable checkout. The stored before file was generated before editing retrieval. Both use temporary rollback-only PostgreSQL data, local Potion embeddings, 34 synthetic passages, graph off and five final slots. Reuse cached query vectors after one warm-up and report the median of three runs per question. Times exclude remote embedding latency. This is independent of the existing Gemini vector index.

| Slice | Mean Recall@5 | MRR@5 | Complete @5 | Median warm ms |
|---|---:|---:|---:|---:|
| All 33 before |0.9939|1.000|32/33|2.907|
| All 33 after |0.9939|1.000|32/33|3.134|
| 10 paired before |1.000|1.000|10/10|3.077|
| 10 paired after |1.000|1.000|10/10|7.567|

Recall is the fraction of each question's required IDs present. MRR uses the first relevant ID. Complete means all required IDs appeared. The 20 single-source questions already had perfect first hits. Secondary cutoff analysis on paired questions found 18/20 required IDs in two slots before and 20/20 after, giving complete coverage on 8/10 then 10/10. No top-five lift. The follow-up still missed the exact fee schedule in both runs. The combined answer appropriately avoided quoting specific amounts there. No empirical case for adding a second semantic ranking model here.

## Review of actual responses

Compare [original Lite](production/before-lite.json), [original Qwen](production/before-qwen.json), [final Lite replay](production/replay-lite.json), [final Qwen replay](production/replay-qwen.json) and [combined replay](production/replay-combined.json). Reproduce formatting and validation with `.venv/Scripts/python -m evaluation.validate` offline. This reuses recorded raw drafts and does not call corrective generation.

* Both models distinguished translation from decoder-only completion and gave the snow example before and after. Both covered the current fee, ID exemption and expired fee. Revised answers cost more with fixed evidence. More words alone do not establish quality.
* On the follow-up, Lite originally said “Self-attention weights tokens based on their relationship within the provided context”. Its revised draft added “calculating normalized scores between query and key vectors”. Qwen already included this mechanism. Both models included a lost-pass example throughout. Original Lite used two bullets after a preamble and Qwen used prose. Neither satisfied exactly two standalone bullets. The revised raw drafts also missed that constraint. Final deterministic rendering met it in both replays. This is a formatting improvement, with production memory retrieval and inclusion tested separately using a rollback fixture. The router keeps real memory-bearing turns on Gemini.
* The first revised Lite fee response failed a literal amount check. The cited passage said “pays nothing” and the model said “pay 0 credits”. The narrow equivalence rule admits this on replay. Negative tests reject an unsupported fee and percentage. Block ownership and exact source text passed for all six final fixed-context replays. This does not establish semantic entailment.
* The combined live draft attributed a causal mask to Orion without specific evidence. Final replay instead says “The excerpts do not establish whether Orion uses a causal mask.” The Qwen replay likewise qualifies exclusive reliance on self-attention. The English patterns cover limited constructions. Broader claims can still be too strong. A check for a missing mechanism uses length as a proxy. Language and example checks use lexical indicators. Never treat these results as comprehensive correctness scores.
* The three combined runs use actual top-five IDs from the revised retriever and fixed synthetic chat history. Only the combined setting changes the supplied evidence. No causal model improvement can be inferred from its lower token use. Hindi checks in this phase were deterministic tests plus the original recorded Hindi cases, without a new live Hindi comparison.

Next evaluate more naturally ambiguous follow-ups, multilingual scope, and independent claim annotations before changing model policy or increasing context.
