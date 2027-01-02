# Retrieval evaluation

The [20 cases](cases.json) pair a short synthetic passage with a question and an expected answer substring. The position of each case identifies its single known source. Examples include easily confused beacon identifiers and paraphrased travel questions.

Run `.venv/Scripts/python -m evaluation.run` from backend against a migrated development database with Gemini configured. This uses quota, rolls back the synthetic workspace and replaces [results.json](results.json). No private library documents enter the experiment. The runner embeds each corpus item and query once and shares those vectors between both methods. PostgreSQL returns up to 16 candidates per ranking. The hybrid method fuses both rankings before selecting five passages.

| Measure | Cosine | Cosine + full text + RRF |
| --- | ---: | ---: |
| Recall@1 | 19/20 | 19/20 |
| Recall@5 | 20/20 | 20/20 |
| Mean reciprocal rank | 0.975 | 0.975 |
| Mean retrieval time | 48.25 ms | 52.36 ms |
| Correct source in generated sample | 4/4 | 4/4 |
| Expected fact in generated sample | 4/4 | 4/4 |
| Mean generation time | 3.05 s | 2.59 s |

The run used gemini-embedding-2 at 768 dimensions and gemini-3.1-flash-lite. Case 9 ranked second in both modes. All other expected passages ranked first. The lexical branch gives exact terms a separate vote. This corpus showed **no ranking improvement** from adding it. Retrieval averaged 4.11 ms longer with fusion. These single-run timings include local SQL calls and ranking, excluding query embedding, ingestion, generation and browser transport. Generation timings include the streamed model request through completion. Four samples per arm are too few to infer a latency advantage.

For the first four questions per mode, the evaluator checks that all citations match the expected chunk and that the expected substring occurs in the answer. The application separately validates every quote. Manual review of the eight answers found all directly addressed the questions and the quotes supported the requested facts (38 seconds, 92 seconds, dogsled, cobalt glass). The Arctic location in case 3 comes from the question. The passage identifies a polar base without specifying the hemisphere. These checks offer limited evidence about faithfulness on longer documents, multi-source questions or conflicting claims. The remaining 16 questions measure retrieval only. Model output and timings can change on rerun.

## Phase 5

Run `.venv/Scripts/python -m evaluation.graph` from backend to reproduce the 12-case comparison. It uses 16 synthetic single-chunk documents, hand-labelled relationships, shared Gemini embeddings and the real PostgreSQL full-text, pgvector, RRF and expansion functions. The transaction rolls back. The script writes [per-case results](graph-results.json) and uses remote quota. Running it again can change latency and provider output.

Recall@k is the average fraction of each question’s relevant chunks returned by rank k. MRR uses the first relevant rank. Mode order alternates. Retrieval times exclude query embedding and answer generation.

| Method | Recall@1 | Recall@5 | MRR | Mean retrieval | Added chunks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hybrid | 0.7083 | 1.0000 | 1.0000 | 54.832 ms | 0 |
| Hybrid with graph | 0.7083 | 1.0000 | 1.0000 | 70.197 ms | 0 |

No gain in recall or rank was measured. Expansion cost 15.365 ms on average in this run. Two questions per mode were sampled for answer generation. Three completed with exact quotes and the expected source sets. One baseline call timed out. Neither this small saturated dataset nor the citation sample establishes a general quality improvement.

### Separate coverage diagnostic

Run `.venv/Scripts/python -m evaluation.graph_probe` to reproduce [the diagnostic](graph-probe.json). It calls production retrieval on the same labelled corpus with a new question about six Atlas functions. The five initial passages excluded Cedar, the reporting service. The expanded context also included Comet, a logging service that was unnecessary. Gemini cited all six required passages exactly, including Cedar, and omitted Comet. At rank five the expanded order contained only four relevant results versus five in the baseline. The benefit was coverage in a seven-passage context. This diagnostic was designed after the main run and is excluded from the benchmark. It does not compare equal passage counts.

The independent live workspace used a test note, PDF, public WAI article and WAI video. One web accessibility entity was supported by all four. A Hindi question returned verified evidence from a PDF, note and a video cue at 69 s. The inspected live questions did not require extra graph passages.

## Phase 5.1

Four questions used the same six synthetic excerpts. The second turn received its configuration's previous answer when available. The baseline used bb475ff. The revised prompt is at 1e365d2. See the quality-*.json records for exact answers and references. These are single observations with no independent grading or claims of statistical significance.

| Configuration | Completed | Mean seconds for successes | Reported total tokens for successes |
| --- | ---: | ---: | ---: |
| Flash-Lite baseline | 4/4 | 2.29 | 6,818 |
| Flash-Lite revised | 4/4 | 2.67 | 6,574 |
| 3.6 Flash revised | 0/4 then 2/4 | 13.43 | 3,338 |

Flash returned one 503 and three timeouts, then two successes, another 503 and a timeout. Failed calls have unknown consumption. Both models were available via the models API and listed on the [Gemini free-tier pricing page](https://ai.google.dev/gemini-api/docs/pricing). Exact project caps require authenticated AI Studio access. Historical user-reported embedding peaks were 96/100 RPM, 28,180/30,000 TPM and 977/1,000 RPD.

The baseline already identified the ML/DL subset relationship. The revision used 43 words instead of 75 and explained learned edges, shapes and objects versus designed features. The six-concept baseline grouped topics in a short table. The revision connected applications and limitations across five excerpts in 307 words versus 111 across three. The follow-up added site transfer and bias monitoring to the jobs and electricity discussion. It still repeated some points. Its initial wording about predictive models overstates an author's forecast. Both successful Flash answers qualified predictions, with no decisive quality advantage. All ten successful responses had exact matching excerpt text. This checks provenance, not entailment. No confirmed truncation was observed.

Run `python -m evaluation.paired` with local weights. Each arm takes five slots with all fixture passages short enough to fit. The 12 saved Gemini hybrid top fives were replayed with all labelled chunks eligible and no original tail ranking. Both scored 0.7083 Recall@1, 1.0 Recall@5 and 1.0 MRR. The separate fresh local model run scored 0.5833, 0.9167 and 0.8814 in both arms. One graph addition did not change aggregate recall. Replay latency excludes ranking. A new Gemini run (`python -m evaluation.graph --equal`) hit daily embedding quota. The original Phase 5 results are unchanged.

A live extraction smoke test used sample(chunks, 9) on the 16 original FACTS in order with one sentence per chunk. Flash-Lite produced eight unique validated entities and six links. All six matched the sampled source, predicate class and target labels. Three sampled links were missed. These simple sentences are not a representative accuracy benchmark.

## Phase 5.2

[Paired local results](graph-52-local.json) use the existing 12 questions and 16 synthetic source documents, including cross-resource joins. Both arms use five slots and the same embeddings. Recall@1 was 0.5833, Recall@5 was 0.9167 and MRR was 0.8814 for both. Mean retrieval latency excluding embedding and generation was 6.435 ms hybrid and 22.566 ms graph. One graph addition was outside the labels. There was no measured gain. MRR uses the first relevant rank with the remaining fused order after the five slots. No older run was overwritten.

A separate three-query integration check used existing workspace vectors. The broad relationship question gained one passage over 12 hybrid hits and both initial answers cited it. The self-attention and knowledge-management questions retained their five and seven baseline hits respectively. This was a production trace with different passage counts, without relevance labels. It cannot establish an accuracy gain.

Two Flash-Lite turns before and after the first prompt change used the same retrieved passages. The first answer went from 196 words and ten citations to 257 and seven. The follow-up went from four numbered sections to zero, 305 words to 151 and thirteen citations to four. Both follow-ups added two previously uncited chunks. The revision moved from repeating a hierarchy to explaining a mechanism. Citation checks use whitespace-normalized contiguous source text. This small comparison preceded the final opening-label adjustment and a multi-subject instruction tightened after browser regression testing.

A read-only extraction over six remaining PDF chunks returned nine entities and zero validated links. It did not publish any backfill. Neither extraction coverage nor factual entailment is guaranteed. Only aggregate measures appear here.

The [Phase 6.5.1 generation comparison](BENCHMARK.md) holds evidence fixed. Its scores are independent of the retrieval metrics above.
