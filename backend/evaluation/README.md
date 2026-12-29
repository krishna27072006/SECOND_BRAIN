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
