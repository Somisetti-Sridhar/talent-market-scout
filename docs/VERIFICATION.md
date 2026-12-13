# Verification record — 12 December 2026

## Automated checks

- Python 3.12, Windows: **18 tests passed**. Includes repeated clarification, plan approval, relevance-based sufficiency, at most two search retries, 251 postings, salary periods/quantiles, malformed data/output, skill evidence rejection, API 429/timeouts/401, web resume conflicts, rejection of synthetic-mode requests, adaptive batch splitting without losing jobs and Himalayas caching/expiry/provenance.
- `pip check`: no broken requirements in the test environment.
- Editable package installation (`pip install -e . --no-deps`): passed, including package metadata and entry point creation.
- `python -m scout.cli --help`: passed. This host's application-control policy blocks newly generated `.exe` console wrappers, so the documented Python-module commands are used.
- Headless Edge desktop and 390px mobile checks passed using a replay of the completed real API sample: clarification, resume, original job links, downloads, no JavaScript errors and no horizontal overflow. This UI check reuses archived real evidence; the separate live graph runs verify provider/LLM integration. Generated job fixtures are restricted to `tests/`; the application and CLI do not expose a synthetic mode.
- Credential scan against the authorized source configuration: passed; no matching secret values in deliverable source/sample files.

## Live integration

Authorized existing credentials were loaded from an external `.env` without copying them into this project. Groq model discovery identified `openai/gpt-oss-120b` as available. Himalayas is now the default public jobs API; it supplies real advertisements, country eligibility and structured salary fields. The adapter preserves timestamps and source URLs and excludes expired records. Earlier Remotive checks are retained as additional real-data samples.

| Sample | Request | Retrieved / analyzed | Relevant | Result |
|---|---|---:|---:|---|
| `samples/clear` | Data Analyst, Bangalore, India, remote eligibility | 37 / 37 | 33 | Real Himalayas postings; 5 comparable INR salaries, low salary confidence |
| `samples/ambiguous` | Engineer, Texas → Software Engineer, Austin, Texas, remote eligibility | 51 / 51 | 49 | Real Himalayas postings; 23 comparable USD salaries |
| `samples/live-clear` | Full-Stack Developer, Worldwide, remote | 2 / 2 | 1 | Three bounded attempts; low-confidence brief |
| `samples/live-ambiguous` | Engineer, Texas → Full-Stack Developer, Austin, Texas, remote | 1 / 1 | 1 | Clarification interrupt/resume, three attempts, low-confidence brief |

Ambiguous samples use **scripted input answers**, not a claimed human conversation. All job records are real provider data. Samples contain source postings, per-ID analysis, tool arguments, plans and final briefs. The earlier Remotive feed contained only 12 listings, which motivated adding the broader Himalayas search API. Provider totals are not treated as analyzed or relevant vacancies.

The initial Himalayas run exposed Groq's 8,000-token-per-minute request-size limit. Batches were reduced to at most five postings/18,000 characters, unnecessary metadata was removed from model prompts, and provider-supplied remote eligibility was made explicit. Failed batches split into smaller batches with a single-posting stopping bound. Model output is capped at 4,096 tokens with low reasoning effort for GPT-OSS. The main samples use the corrected analysis; three missing analyses in the clear sample were recovered with individual live calls, with that recovery recorded in run notes.

The running HTTP service independently rejected a `demo: true` payload with status 422. The UI has no synthetic-mode control.

`python -m scripts.audit_samples` passed for both main samples: all 88 retrieved records analyzed, original Himalayas source URLs present, no generated IDs, insight support counts consistent, and every retained skill quote present in its source text. Salary data remains in its original currency; only comparable disclosed fields enter the statistics.

The initial default Llama model returned `model_not_found`; it was replaced with a model confirmed by the provider's model-list endpoint. No API key values were logged. Initial Windows package loading failed with the newest SDK's native dependency; the tested compatible stack is pinned in `pyproject.toml`. The sample logs retain rejected out-of-plan tool calls and skill claims, demonstrating guardrail behavior. Later title normalization accepts harmless capitalization/hyphen variants while retaining plan bounds.

## Not verified

Adzuna live retrieval requires credentials that were not present in the supplied configuration. Its adapter and failure handling have automated tests. Public hosting, multi-user authentication, durable restart recovery and GitHub Actions execution are not claimed. A local captioned walkthrough is generated separately; it is not a personal narrated recording or an uploaded submission link.
