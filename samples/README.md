# Sample runs

- `clear/`: real Himalayas postings and Groq analysis, Data Analyst / Bangalore, India (remote eligibility); no clarification.
- `ambiguous/`: real Himalayas postings and Groq analysis, Engineer / Texas; resumes with Software Engineer / Austin, Texas (remote eligibility).
- `live-clear/`: real Remotive postings and Groq analysis, Full-Stack Developer / Worldwide.
- `live-ambiguous/`: real Remotive postings and Groq analysis, Engineer / Texas clarified with scripted sample answers to Full-Stack Developer / Austin, Texas.

Each folder contains the final JSON and Markdown, question/answer history, normalized real posting evidence, extracted skill quotes, and search history. **All delivered sample briefs use real job advertisements.** Confidence follows the evidence actually retrieved; the older Remotive examples have very small samples. Original source links and attribution are preserved. Data reflects collection time and will change. Clarification responses are scripted sample inputs, not invented job data or a claimed human conversation.

Regenerate the main samples with `python -m scripts.live_samples --env-file PATH`. This makes live LLM/API calls. Synthetic fixtures exist only inside automated tests.

The public Austin sample abbreviates one employer list of product examples. Its supporting quote uses the original shorter phrase. Counts, source links and salary fields are unchanged.
