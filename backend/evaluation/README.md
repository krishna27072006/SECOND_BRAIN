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
