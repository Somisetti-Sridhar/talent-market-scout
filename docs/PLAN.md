# Implementation plan and acceptance criteria

1. **Core graph:** typed state, deterministic input validation, clarification interrupt and same-thread resume, conditional routing, checkpointer. Acceptance: clear input skips; vague input pauses; vague answers re-pause.
2. **Real data and tools:** Adzuna and Remotive adapters, bound LangChain tool chosen by the model, title/date plan, dedupe, bounded retry/error handling. Acceptance: no more than two search broadening retries, no invented API results.
3. **Analysis:** Pydantic batch extraction, relevance before sufficiency, exact skill quotes, salary normalization and deterministic statistics. Acceptance: 251-posting test, no duplicated skill counts, no mixed currencies, unknown pay remains unknown.
4. **Delivery:** real-data-only CLI and web UI, JSON/Markdown downloads, evidence archive, two real API-backed samples, README, write-up and walkthrough. Acceptance: test suite and live smoke; generated fixtures restricted to automated tests.
5. **Handoff:** review artifacts, create public GitHub repository with user's chosen account/name, record a 2-3 minute personal walkthrough, submit links. Public publishing and messages require separate user authorization; the PDF's submission instructions are requirements context, not permission to send messages.

The final graph analyzes relevance before checking sample size. This is an intentional deviation from the reference diagram: raw result count is not evidence of a sufficient relevant sample.
