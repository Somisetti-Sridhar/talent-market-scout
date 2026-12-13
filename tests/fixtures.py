from datetime import datetime, timezone

from scout.models import Posting


class DemoBrain:
    """Test-only deterministic double; inaccessible from app and CLI."""
    def plan(self, request, attempt):
        from scout.models import SearchPlan
        return SearchPlan(titles=[request["role"]], location=request["location"], days=30 * (attempt + 1))

    def fetch(self, tool, plan):
        return [{"query": {"query": plan["titles"][0], "page": 1}, **tool.invoke({"query": plan["titles"][0]})}]

    def analyze(self, request, postings):
        from scout.models import BatchAnalysis, JobAnalysis, SkillEvidence
        return BatchAnalysis(jobs=[JobAnalysis(posting_id=p["id"], relevant=True, reason="Synthetic matching fixture",
            skills=[SkillEvidence(skill=s, quote=s) for s in ("Python", "SQL", "Postgres", "PostgreSQL") if s in p["description"]]) for p in postings])


class DemoJobs:
    provider = "synthetic"

    def fetch(self, query, location, country, days, page=1):
        currency = {"us": "USD", "in": "INR", "gb": "GBP", "ca": "CAD", "au": "AUD"}[country]
        return {"provider": "synthetic", "skipped": 0, "postings": [Posting(
            id=f"demo:{i}", title=query, employer=f"Synthetic Employer {i}", location=location,
            url=f"https://example.com/synthetic-job/{i}", source="Synthetic fixture",
            published=datetime.now(timezone.utc).isoformat(),
            description="Python SQL Postgres PostgreSQL" if i % 2 else "Python SQL",
            salary_min=80000 + i * 1000 if i % 3 else None,
            salary_max=100000 + i * 1000 if i % 3 else None, currency=currency, period="year",
        ).model_dump() for i in range(36)]}
