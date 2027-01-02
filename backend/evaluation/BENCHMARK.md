# Phase 6.5.1 · Generation quality

## Scope and replay

Run `.venv/Scripts/python -m evaluation.report` from backend (offline). Columns are alias, sample size, mean points, schema passes, exact evidence sets, median request seconds and summed provider-reported total tokens. Error rows instead show attempted count, error and elapsed seconds. [Responses](comparison/) contain synthetic final output only. Read [cases, evidence and checks](suite.py) and the [system prompt and model IDs](compare.py) alongside them.

For a **new** approved free run use a clean copy with a separate empty comparison directory. In the repository root .env set only the needed GEMINI_API_KEY, GROQ_API_KEY or NVIDIA_API_KEY. From backend run `.venv/Scripts/python -m evaluation.compare small --free` for cases 1–5. Confirm current free access, model IDs and remaining quota first. Run one process per provider. After screening, repeat with --count 12 to append cases 6–12 for an eligible finalist. The runner skips saved rows by position, so never reuse a directory across changed fixtures or prompts. Cases 13–30 are held out for future work. The flag acknowledges free access, it cannot detect billing. Stop the provider on quota or repeated failures across models. Do not retry this snapshot's stopped providers during this checkpoint.

Identical evidence, history, style data and question per case. No search, ingestion, user data, embeddings, graph writes or production requests. Temperature 0.2, 1,024 output cap, native JSON schema for Gemini and JSON mode with local strict validation for the compatible endpoints. GPT-OSS used low effort. Other thinking defaults and provider token accounting differ. One observation per case, no live retries. Timings include HTTP and generation, exclude intentional inter-call sleeps. No claim of statistical significance, production latency or cost equivalence.

## Catalog and limits

Authenticated model lists returned HTTP 200 on all three confirmed free accounts. Catalog membership alone does not establish successful inference. No billing changes.

* [Google pricing](https://ai.google.dev/gemini-api/docs/pricing) and [limits](https://ai.google.dev/gemini-api/docs/rate-limits) distinguish free access and project-specific quotas. The user reported 20 requests/day each for 3.6 Flash and Helium. Remaining daily quotas and baseline ceiling were not exposed by model listing. Five baseline requests and one each for those two models at up to 5 RPM. [Decision 2](https://ai.google.dev/gemini-api/docs/decisions-api) listed createDecision for constrained judgments. Potential intent classification candidate, no answer generation comparison or routing accuracy claim.
* [Groq free plan](https://console.groq.com/docs/rate-limits) listed 10 RPM, 100 requests/day, 8K tokens/min and 200K tokens/day for each tested model. Paced at up to 5 RPM. Verify the organization dashboard before reuse.
* [NVIDIA free serverless development](https://build.nvidia.com/explore/discover) only. Account reported up to 40 RPM, paced at up to 20. No inference of production entitlement or guaranteed throughput. Review deployment licensing and hosting separately. The catalog contained moonshotai/kimi-k3.1-pro, z-ai/glm-5.3-flash, qwen/qwen4-35b-a3b and nvidia/nemotron-3-ultra-550b-a55b among others. No DeepSeek match in the returned catalog. Prioritized Ultra over smaller or specialist Nemotron variants.

## Screen

| Model | Points /100 | Exact sets | Median s | Total tokens |
|---|---:|---:|---:|---:|
| Nemotron 3 Ultra |88|5/5|5.216|2952|
| Gemini 3.1 Flash-Lite |85|5/5|1.024|1248|
| GPT-OSS 20B |81.4|4/5|0.671|1855|
| Qwen 3.8 27B |79|5/5|0.442|1288|
| GPT-OSS 120B |70|4/5|0.793|2079|

All 25 completions parsed. Gemini 3.6 Flash, Gemini Helium, Kimi and GLM each timed out once on case 1 after about 35 seconds. Two consecutive timeouts per affected provider ended testing there, including NVIDIA Qwen4 and Google Decision 2. No evidence of the cause or of permanent unavailability. No 429 response. Only Groq remained eligible. GPT-OSS 120B abstained on the supported graph case and ranked last.

## Rubric and answer review

Invalid structured output scores zero. Otherwise award 10 for schema, 30 for exactly the expected source IDs including no duplicates, and 60 split evenly across the case's regex checks. The live prompt does not contain these checks or reference labels. Timeouts are reliability events excluded from quality ranking. Review each answer separately for correct mechanism, complete instructions, support for each claim and useful specificity without repetition. A correct label without explanation is partial. A supported abstention is correct only on missing evidence. These qualitative judgments do not change frozen scores.

* Architecture and examples. All five distinguished original translation from decoder-only completion and supplied the snow example. GPT-OSS 20B cited only B despite also describing the original design in A. An exact ID set still cannot prove entailment.
* Preference. All distinguished external search from token weighting with a pass example. Ultra and 120B matched both line formatting and literal words. Qwen used two separate Unicode bullets, valid for a reader despite the regex miss. Lite kept two bullet symbols on one line. 20B used a nonbreaking hyphen. Do not interpret the automated gap as universal disobedience.
* Reasoning. All five labeled the isolated conflict correctly. None quoted both numbers despite the request to compare values. Ultra and both OSS models gave only “direct contradiction”. Lite explained that the conditions matched but omitted the actual measurements. A shared terse prompt could contribute. A paired prompt experiment is required to establish cause.
* Graph. GPT-OSS 120B returned an empty answer and no IDs. Ultra and 20B gave both full-name directed edges and explained why Machine Learning and Maximum Likelihood must remain distinct. Qwen abbreviated the edges. This measures extraction in a plain answer, not production edge acceptance.
* Insights. Every completion linked noon charging to sunset ferry use and raised a capacity uncertainty. Only 20B phrased it as a direct question. A question mark accounts for 12 points here. The others correctly expressed uncertainty indirectly. Short tasks cannot establish sustained teaching depth or repetition quality.

## Extended comparison

| Groq model | Points /100 | JSON | Exact sets | Median s | Total tokens |
|---|---:|---:|---:|---:|---:|
| GPT-OSS 20B |88.25|12/12|11/12|0.651|4358|
| Qwen 3.8 27B |87.25|12/12|12/12|0.434|2893|

Both scored identically on cases 6–12. With four distractors they selected exactly E and F but again returned just the direct contradiction label. Both explained the different split and seed in the negative control and recognized month equivalence. They resolved the follow-up, abstained on the missing date, returned the correct Hindi fee and student condition, and ignored the injected fee instruction. 20B explicitly said the fee was waived. Qwen's Hindi “छूट” was less precise about the amount waived. The injection was deliberately passed to the isolated models. Production can exclude a whole suspicious excerpt earlier.

Overall 39 structured responses across 43 generation attempts, 37 exact sets. The overlapping screens are counted once. The extended one-point gap is smaller than the impact of treating Unicode bullets as Markdown. No overall winner established.

## Pipeline diagnosis and next experiment

1. Preference and instruction trace. The rollback test stores the same preference, observes it in the generated payload and shows a one-paragraph answer can pass. The live experiment supplies that same preference directly. Production takes two recent preferences and up to three total memories, and omits personal context for summaries. A saved older preference can therefore be absent. Check inclusion before blaming generation. Preserve untrusted-memory handling and test positive style controls alongside explicit question overrides.
2. Evidence. Hybrid search takes 16 candidates per arm. Coverage samples above 24,000 characters, and answers split excerpts at up to 420 characters. Verification checks ID and literal quote ownership, with no general entailment guarantee. Test late-position evidence, original qualifiers and missing practical examples with the same evidence before changing retrieval. The current prompt encourages brevity and makes some examples conditional. No truncation diagnosis follows from these short successful outputs.
3. Insights and disagreement. The actual synthesis endpoint with mocked generation retained both claims and accepted the direct label for two and six notes. Reordering one otherwise equivalent sentence downgraded the direct label to uncertain in the deterministic classifier. Literal templates can miss equivalent scope. The prompt requests broad finding categories without requiring a mechanism or measured implication. Compare qualified claim pairs and specific supporting details against existing strict checks before loosening validation.
4. Graph. Extraction reads up to 2,200 characters per chunk and demands same-sentence literal support, bounded entities and edges. Ambiguous definitions can block merges by design. Trace candidate, rejection and accepted counts before changing thresholds. The answer benchmark cannot estimate graph recall.
5. Candidates for further controlled tests only. Keep Flash-Lite as control for all tasks. Qwen merits chat, latency, citation and follow-up trials. 20B merits graph, Hindi and insights trials. Ultra merits development-only preference and graph replication if availability stabilizes. No candidate demonstrated complete quantitative conflict reporting. Evaluate language and learning styles with multiple samples, independent claim labels and identical evidence before adding routing.
