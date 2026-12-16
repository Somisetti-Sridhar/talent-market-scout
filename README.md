# Talent Market Scout

A Python LangGraph agent that turns a hiring request into an evidence-backed market brief. It pauses for missing details, lets an LLM choose jobs API tool calls, checks relevance, broadens a thin search at most twice, and exports Pydantic-validated JSON and Markdown with traceable posting IDs.

[Technical documentation](docs/TECHNICAL.md) | [One-page write-up](docs/WRITEUP.md) | [Verification](docs/VERIFICATION.md)

## Explore two real searches

| Request | Relevant / analyzed | Comparable salaries | Run artifacts |
|---|---:|---:|---|
| Data Analyst in Bangalore | 33 / 37 | 5 INR | [Brief](samples/clear/brief.md) · [JSON](samples/clear/brief.json) · [Questions](samples/clear/questions.json) |
| Engineer in Texas, clarified to Software Engineer in Austin | 49 / 51 | 23 USD | [Brief](samples/ambiguous/brief.md) · [JSON](samples/ambiguous/brief.json) · [Questions](samples/ambiguous/questions.json) |

Both searches cover remote eligibility. The Bangalore example shows why disclosure matters. Only five listings support the annual pay comparison, so the brief flags limited evidence. Follow a finding's posting IDs into its [source evidence](samples/clear/evidence.json) to check the underlying advertisements.

## Quick start

Use Python 3.11 or newer. The test environment uses Python 3.12. From a PowerShell terminal in the repository, run

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m uvicorn scout.web:app --host 127.0.0.1 --port 8765
```

Open [the local app](http://127.0.0.1:8765), choose **Open saved brief**, and select `samples/ambiguous/brief.json`. This works without credentials. Explore the skills chart, filter findings by confidence, and inspect the postings behind a finding. The browser restores the last completed brief in the same tab.

For live research, stop the server, copy `.env.example` to `.env` if you have no existing configuration, and fill in the Groq key. Restart the server or use the CLI. The commands below assume an active virtual environment. Use `.venv/Scripts/Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

Windows convenience launcher: `./start.ps1`, or `./start.ps1 -EnvFile PATH -Port 8765`. It uses the project virtual environment, falling back to the workspace's parent virtual environment when present. For the exact tested dependency snapshot, install `requirements.lock.txt` before `pip install -e . --no-deps`.

## Live run

Copy `.env.example` to `.env` and set either `GROQ_API_KEY` or `OPENAI_API_KEY`. `LLM_PROVIDER` can be `groq` or `openai`; set `LLM_MODEL` accordingly. Groq defaults to `openai/gpt-oss-120b`; OpenAI defaults to `gpt-4.1-mini`. Keys remain server-side. Never commit `.env`.

```powershell
python -m scout.cli --role "Data Analyst" --location Worldwide --work-mode remote --output output/live
python -m scout.cli --role Engineer --location Texas --approve-plan
```

An existing private `.env` can be referenced with `--env-file PATH`; it is not copied. For the web server, set `SCOUT_ENV_FILE` to that path before starting it. LLM calls may incur provider charges.

**Himalayas (default)** is a public remote-jobs API with country eligibility filters, pagination, real employer descriptions and structured salary fields. Searches are cached for one hour. The adapter excludes expired postings, preserves original source/application URLs, and records collection time. Its `pubDate` is a last-update timestamp, so reports explicitly distinguish it from original publication. A remote role eligible in India is not necessarily an on-site opening in Bangalore.

**Remotive** works without jobs credentials and covers remote roles only. Choose `Worldwide` for globally eligible remote jobs, or a specific city/country to check eligibility. It is not a substitute for local on-site market coverage. The complete feed is cached for six hours to respect the provider's suggested request rate; postings include attribution and original links.

**Adzuna** supports geographic searches with credentials:

```powershell
python -m scout.cli --provider adzuna --role "Data Analyst" --location Bangalore --country in --currency INR
```

Set `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. Supported country/currency pairs: us/USD, gb/GBP, in/INR, ca/CAD, au/AUD. Currency is the comparison currency, not an FX conversion setting. Different currencies are excluded from pay comparison.

## Graph

```mermaid
flowchart TD
    A[Intake and validate typed request] --> B{Clear role and location?}
    B -->|no| C[interrupt: ask 1-2 questions]
    C -->|Resume with specific answers| D[LLM search plan]
    C -->|Still ambiguous| C
    B -->|yes| D
    D --> E[Optional plan approval interrupt]
    E --> F[LLM chooses bound search_jobs tool calls]
    F --> G[Dedupe and batch LLM relevance / skill analysis]
    G --> H{Enough relevant postings or 3 attempts used?}
    H -->|no| D
    H -->|yes| I[Python statistics and Pydantic Brief]
    I --> J[JSON and Markdown]
```

The sufficiency decision happens **after relevance analysis** so irrelevant results cannot satisfy the target. Batches are at most five postings and approximately 18,000 characters to fit the verified Groq token allowance; more than 200 postings are supported across batches. Previously analyzed IDs are reused across search retries. A maximum of 600 deduplicated postings, six tool calls per attempt and three attempts bound cost. Provider-reported totals are preserved as estimates but never substituted for the number of relevant postings actually analyzed.

## State, field by field

| Field | Meaning |
|---|---|
| `request` | Validated role, location, seniority, work mode, country and currency |
| `questions` | Targeted missing/ambiguous fields |
| `conversation` | Questions and user resume answers |
| `plan` | Title variants, enforced geography, days, target size |
| `attempts` | Completed fetch attempts; maximum 3 |
| `postings` | Normalized, deduplicated source records |
| `analyses` | Per-ID relevance and verbatim skill evidence |
| `notes` | Sanitized failures and methodological assumptions |
| `searches` | Tool arguments, counts, provider and effective plan |
| `brief` | Validated structured output |
| `mode` | `live` in application runs; test fixtures are isolated under `tests/` |

`InMemorySaver` checkpoints each graph run under a unique thread ID. `interrupt()` pauses execution; `Command(resume=answers)` resumes that same ID. Another vague response pauses again. The optional plan interrupt accepts approval or an edited plan. In-memory sessions do not survive a process restart.

## Evidence and statistics

- The LLM creates a Pydantic `SearchPlan` and `BatchAnalysis` through `with_structured_output`. The public jobs API is a LangChain `@tool` bound using `bind_tools`; the live model chooses calls, titles and pagination within the plan.
- Python constructs the final Pydantic `Brief`. This deliberately avoids allowing a model to rewrite verified counts or invent numbers. Insight support counts equal the number of listed evidence IDs. The readable brief uses the same validated object.
- Demand is the relevant retrieved sample, **not total vacancies**. Employer counts and publication recency are sample measures.
- Pay disclosure includes explicit salary text; comparable pay requires known currency, both range bounds and period. Predicted pay is excluded. Hourly × 2,080; weekly × 52; fortnightly × 26; monthly × 12; no FX guesses. Remotive salary text is parsed only with explicit currency, range and period.
- Salary median and middle 50% use linearly interpolated quantiles of annualized range midpoints, not individual workers' actual pay. Fewer than five comparable salaries suppresses a recommended band.
- Skills are verified against verbatim source quotes, normalized (e.g. Postgres/PostgreSQL), then counted once per posting. Invalid IDs, duplicates and incomplete model batches are rejected.
- High confidence requires at least 50 supporting postings, Medium at least 15, otherwise Low. Pay also requires 70%/30% normalized coverage. These are transparent sample-size heuristics, not statistical confidence intervals.
- Outlook must use the assessment's three-value enum, but postings cannot measure talent supply. The implementation uses a clearly qualified Competitive default and a demand-based Hard to fill proxy (50+ postings and 20+ employers). It never infers Favourable from a small sample.

## Outputs and verification

Every CLI run writes `brief.json`, `brief.md`, `questions.json` and `evidence.json`. Evidence preserves real posting descriptions, per-posting skill quotes, source URLs and search plans for audit. `samples/clear` and `samples/ambiguous` are real Himalayas/Groq runs. Earlier real Remotive checks remain in `samples/live-clear` and `samples/live-ambiguous`. No synthetic market briefs are delivered. Sample clarification answers are scripted to exercise the pause; job data is fetched from the real API.

```powershell
python -m pytest -q
python -m scripts.audit_samples
```

Tests cover clear/vague requests, repeated clarification, optional approval, bounded retries, irrelevant results, 251 postings, mixed salary periods, hallucinated evidence, malformed model responses, HTTP timeouts/429/401, tool bounds, and web pause/resume. See [verification](docs/VERIFICATION.md) for actual run results.

## Known limitations

Local application, not a multi-user production service. Bind to localhost; no authentication or durable sessions. LLM relevance is not independently ground-truthed. Ambiguity detection uses a small explicit vocabulary, so unusual vague titles can slip through. Descriptions are truncated to 6,000 characters, and Adzuna supplies snippets. Conservative deduplication may merge legitimate identical openings. Missing publication dates remain in the sample with unknown recency. Remote eligibility depends on provider filters plus LLM interpretation. API schemas, models and rate limits can change. External-provider failures produce explicitly incomplete briefs, never synthetic replacements. Saved briefs are dated research snapshots, not a promise that every listing is still open; rerun the search to refresh data.

## Sources

- [LangGraph interrupts and resume](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [Adzuna search API](https://developer.adzuna.com/docs/search)
- [Remotive API documentation, attribution and rate guidance](https://github.com/remotive-com/remote-jobs-api)
- [Himalayas public jobs API, salary fields, country filters and attribution](https://himalayas.app/api)
