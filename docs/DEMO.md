# 2–3 minute walkthrough script

`output/walkthrough.webm` is a 2-minute-20-second captioned walkthrough that replays a saved real Himalayas/Groq run in the UI and shows source excerpts. Replay is disclosed in the captions; no job data is generated. It has no audio and does not impersonate a personal presentation. `scripts/record_walkthrough.cjs` regenerates it. The guide below can also be used to record your own narrated version for the interview.

**0:00–0:25 — What it does.** Show the UI. “The Scout builds a provider-sample market brief using real job advertisements. Himalayas is the default, with Remotive and Adzuna alternatives. Every insight traces back to source IDs.” Open a dated saved real brief if a provider is slow and identify it as a saved run.

**0:25–1:05 — Clarification.** Enter Engineer / Texas. Click build. Show the targeted questions. Answer Software Engineer / Austin, Texas. Explain `interrupt()`, `InMemorySaver`, thread ID and `Command(resume=...)` in `scout/graph.py`. Show that answering Engineer again would pause again.

**1:05–1:35 — Tools and routing.** Show `LiveBrain.fetch` in `scout/llm.py` and `@tool` in `scout/providers.py`. The model chooses calls within a validated plan. Explain why sufficiency follows relevance analysis and why there are at most three total searches.

**1:35–2:10 — Evidence and output.** Open JSON and Markdown. Point to a skill insight's IDs and matching quotes in `evidence.json`. Explain once-per-posting skill counts, midpoint salary quantiles, missing-pay handling and confidence thresholds. Mention that postings measure demand, not candidate supply.

**2:10–2:40 — Robustness.** Run `python -m pytest -q`. Show tests for 251 postings, rate limits and vague answers. Explain the in-memory restart limitation and which integrations were verified live.

Record your own voice with your screen recorder, review the video for secrets, and upload only when ready. Never open the private `.env` during recording. Suggested submission: public repository URL, `docs/WRITEUP.md` link and walkthrough URL.
