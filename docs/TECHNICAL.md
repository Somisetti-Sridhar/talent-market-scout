# Talent Market Scout technical guide

[Quick start](../README.md) | [Design summary](WRITEUP.md) | [Test results](VERIFICATION.md)

## Execution model

The [CLI](../scout/cli.py) and [FastAPI service](../scout/web.py) invoke the same [graph](../scout/graph.py). A caller supplies a validated hiring request, a jobs provider and a plan approval preference. Each run has a unique thread ID. The [state schema](../scout/models.py) separates the request, conversation, current plan, search log, accumulated postings, analyses, notes and final brief.

| Node | Decision and state change |
|---|---|
| Intake | Validate geography, currency and work mode. Ask for missing or broad roles and locations. |
| Clarify | Pause with field-specific questions. Merge allowed answers, validate again and repeat if needed. |
| Plan | Generate up to three title variants. Preserve the requested location. Set the search window to 30, 60 or 90 days according to the attempt. |
| Approval | When enabled, pause before each fetch. Accept approval or a validated replacement plan. Geography stays fixed. |
| Fetch | Bind the selected provider as a LangChain tool. Allow at most six calls per attempt and retain up to 600 deduplicated records. |
| Analyze | Process unseen posting IDs in sequential batches. Check relevance, identity and skill quotations. |
| Brief | Stop once the relevant count reaches the target or three fetches finish. Otherwise return to planning. Build a validated brief and render Markdown from it. |

The model handles planning, tool selection and text interpretation. [Python aggregation](../scout/analysis.py) owns numerical claims. This lets a reviewer trace a finding back to recorded advertisements even when subsequent searches return different listings.

## Run the HTTP workflow

Start the server using the [setup instructions](../README.md#quick-start) with live credentials configured. Open [/docs](http://127.0.0.1:8765/docs) for the request schemas. The following PowerShell example deliberately triggers clarification.

```powershell
$base = 'http://127.0.0.1:8765/api/runs'
$body = @{
    request = @{ role='Engineer'; location='Texas'; country='us'; currency='USD'; work_mode='remote' }
    provider = 'himalayas'
    approve_plan = $true
} | ConvertTo-Json -Depth 5
$run = Invoke-RestMethod -Method Post -Uri $base -ContentType 'application/json' -Body $body
$run.pause.questions
$resume = "$base/$($run.run_id)/resume"
$answers = @{ answers = @{ role='Software Engineer'; location='Austin, Texas' } } | ConvertTo-Json
$run = Invoke-RestMethod -Method Post -Uri $resume -ContentType 'application/json' -Body $answers
$run.pause.plan
```

Review the returned plan. To approve it, run the following block once per approval pause. A thin sample may trigger another plan. Check the returned status before resuming.

```powershell
if ($run.pause.kind -eq 'plan_approval') {
    $run = Invoke-RestMethod -Method Post -Uri $resume -ContentType 'application/json' -Body '{"answers":true}'
}
$run.status
$run.pause.plan
$run.brief.summary
```

To edit a plan, send the complete plan object as `answers`. It accepts one to three titles, a location, 1 to 90 days and a target of 1 to 300. A completed response includes `run_id`, `status`, `brief` and `markdown`.

## Checkpoints and concurrency

LangGraph replays an interrupted node on resume. Clarification accumulates answers locally until validation succeeds. External job searches occur downstream of approval, so replaying the question does not reissue a search. The server passes `Command(resume=...)` with the original thread ID and serializes operations per run.

The registry holds 100 runs per process. Use one worker on localhost. A restart clears the registry and all unfinished checkpoints. A downloaded brief restores a completed report in the browser. It cannot resume an interrupted graph.

| HTTP status | Recovery |
|---|---|
| 400 | Configure the selected model provider and restart the server. |
| 404 | Check the run ID. Restart the request if the server restarted. |
| 409 | Wait for the active request or check whether it already completed. |
| 422 | Check the provider name, request fields and supported values. |
| 503 | Save completed reports before restarting a full local registry. |

## Evidence and failure handling

[Provider adapters](../scout/providers.py) normalize listings into a common Posting schema. The jobs client bounds transport retries. If model planning fails, the graph uses the requested title and records the fallback. A failed tool selection leaves an explicit note. Provider failures never generate replacement advertisements.

[Model calls](../scout/llm.py) treat job descriptions as untrusted text. Structured output gets two attempts. Analysis batches contain at most five postings and roughly 18,000 characters. An ID mismatch or repeated failure splits a batch. An unrecoverable single record is excluded with a note. A retained skill must appear in its exact supporting quote in the title or description.

For each finding, join `insights[].evidence_ids` to `sources[].id` in the brief and then to `postings[].id` and `analyses[].posting_id` in the evidence file. Count each normalized skill once per relevant posting. The annual salary calculation takes the midpoint of each compatible range after converting its period. It excludes predicted pay and incompatible currencies. The recommended band needs five comparable records. The middle 50% describes advertised midpoints, with no adjustment for seniority or local cost of living.

## Reproduce the checks

```powershell
python -m pytest -q
python -m scripts.audit_samples
```

Both checks work offline. The audit checks ID coverage, source hosts, relevance counts, support counts and verbatim skill evidence for the two primary runs. To create a fresh snapshot without changing the checked-in samples, use a separate output directory.

```powershell
python -m scout.cli --role "Data Analyst" --location Bangalore --country in --currency INR --work-mode remote --output output/research
```

The CLI writes the brief in JSON and Markdown alongside questions and evidence. Live runs send the hiring request and job text to the configured model provider. Keep credentials in the server environment. The local service has no authentication. A shared deployment would need access controls, durable checkpoints, per-user isolation, retention rules and spending limits.
