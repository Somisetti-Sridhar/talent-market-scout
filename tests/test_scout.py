from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.types import Command

from scout.analysis import annual_salary, batches, confidence, dedupe, percentile
from tests.fixtures import DemoJobs, DemoBrain
from scout.graph import build_graph
from scout.models import Brief, HiringRequest
from scout.providers import make_jobs_tool, request_json


def run(brain=None, client=None, request=None, **kwargs):
    graph = build_graph(brain or DemoBrain(), client or DemoJobs(), demo=True, **kwargs)
    config = {"configurable": {"thread_id": "test"}, "recursion_limit": 60}
    state = graph.invoke({"request": (request or HiringRequest(role="Data Analyst", location="Bangalore")).model_dump()}, config)
    return graph, config, state


def test_clear_request_and_evidence():
    _, _, state = run()
    brief = Brief.model_validate(state["brief"])
    assert state["attempts"] == 1
    assert brief.metrics["relevant_postings"] == 36
    assert brief.metrics["skills"]["PostgreSQL"] == 18
    assert brief.metrics["skills"]["Python"] == 36
    assert brief.metrics["pay_disclosure_share"] == pytest.approx(24 / 36, abs=.0001)
    assert all(i.postings == len(i.evidence_ids) for i in brief.insights)


def test_vague_answers_repause_same_thread():
    graph, config, state = run(request=HiringRequest(role="Engineer", location="Texas"))
    assert len(state["__interrupt__"][0].value["questions"]) == 2
    state = graph.invoke(Command(resume={"role": "Engineer", "location": "Texas"}), config)
    assert state["__interrupt__"]
    state = graph.invoke(Command(resume={"role": "Software Engineer", "location": "Austin, Texas"}), config)
    assert state["brief"]
    assert len(state["conversation"]) == 2
    assert state["request"]["location"] == "Austin, Texas"


def test_plan_approval_and_edit():
    graph, config, state = run(approve_plan=True)
    assert state["__interrupt__"][0].value["kind"] == "plan_approval"
    state = graph.invoke(Command(resume=True), config)
    assert state["brief"]


class EmptyJobs:
    provider = "empty"
    def fetch(self, *args):
        return {"postings": []}


def test_thin_market_stops_after_two_retries():
    _, _, state = run(client=EmptyJobs())
    assert state["attempts"] == 3
    assert [s["plan"]["days"] for s in state["searches"]] == [30, 60, 90]
    assert state["brief"]["metrics"]["salary"] is None
    assert state["brief"]["metrics"]["pay_disclosure_share"] is None


def test_irrelevant_results_do_not_satisfy_target():
    class Irrelevant(DemoBrain):
        def analyze(self, request, postings):
            value = super().analyze(request, postings)
            for job in value.jobs:
                job.relevant = False
            return value
    _, _, state = run(brain=Irrelevant())
    assert state["attempts"] == 3
    assert state["brief"]["metrics"]["relevant_postings"] == 0


def test_large_batches_and_deduplication():
    base = DemoJobs().fetch("Data Analyst", "World", "us", 30)["postings"][0]
    postings = [{**base, "id": str(i), "employer": f"Employer {i}", "url": f"https://example.com/{i}"} for i in range(251)]
    class ManyJobs:
        provider = "test"
        def fetch(self, *args):
            return {"postings": postings + postings}
    class RecordingBrain(DemoBrain):
        sizes = []
        def analyze(self, request, batch):
            self.sizes.append(len(batch))
            return super().analyze(request, batch)
    brain = RecordingBrain()
    _, _, state = run(brain=brain, client=ManyJobs())
    assert sum(brain.sizes) == 251
    assert max(brain.sizes) <= 50
    assert len(state["postings"]) == 251
    assert len(list(batches([{**base, "description": "x" * 6000}] * 201))) > 20


def test_salary_periods_and_missing_values():
    base = {"salary_min": 40, "salary_max": 60, "currency": "USD", "period": "hour"}
    assert annual_salary(base, "USD") == 104000
    assert annual_salary({**base, "period": "month"}, "USD") == 600
    assert annual_salary({**base, "predicted_salary": True}, "USD") is None
    assert annual_salary(base, "INR") is None
    assert annual_salary({**base, "salary_max": None}, "USD") is None
    assert annual_salary({**base, "salary_min": 100}, "USD") is None
    assert percentile([10, 20, 30, 40], .25) == 17.5
    assert confidence(60, .2) == "Low"
    from scout.analysis import normalize_skill
    assert normalize_skill("MS Excel") == normalize_skill("Microsoft Excel") == "Excel"
    assert normalize_skill("data modelling") == normalize_skill("data modeling")


def test_hallucinated_quotes_are_rejected():
    from scout.models import SkillEvidence
    class BadQuotes(DemoBrain):
        def analyze(self, request, postings):
            result = super().analyze(request, postings)
            result.jobs[0].skills.append(SkillEvidence(skill="Kubernetes", quote="Kubernetes"))
            return result
    _, _, state = run(brain=BadQuotes())
    assert "Kubernetes" not in state["brief"]["metrics"]["skills"]
    assert any("Rejected skill" in note for note in state["notes"])


def test_malformed_model_output_does_not_crash():
    class Broken(DemoBrain):
        def plan(self, *args):
            raise ValueError("bad response")
        def analyze(self, *args):
            raise ValueError("bad response")
    _, _, state = run(brain=Broken())
    assert state["brief"]["metrics"]["relevant_postings"] == 0
    assert state["attempts"] == 3


def test_failed_large_analysis_batch_is_split_without_losing_jobs():
    class SmallContext(DemoBrain):
        def analyze(self, request, postings):
            if len(postings) > 2:
                raise RuntimeError("Provider request size limit")
            return super().analyze(request, postings)
    _, _, state = run(brain=SmallContext())
    assert len(state["analyses"]) == len(state["postings"]) == 36
    assert state["brief"]["metrics"]["relevant_postings"] == 36
    assert any("smaller batches" in note for note in state["notes"])


def test_api_retry_limits_and_safe_errors():
    calls, waits = [], []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "999"})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match="rejected"):
            request_json("https://example.com", {"app_key": "SECRET"}, client, waits.append)
    assert len(calls) == 3
    assert waits == [10, 10]


def test_timeout_and_nonretryable_error():
    def timeout(request):
        raise httpx.ReadTimeout("private data")
    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        with pytest.raises(RuntimeError, match="three attempts"):
            request_json("https://example.com", {}, client, lambda _: None)
    calls = []
    def denied(request):
        calls.append(1)
        return httpx.Response(401)
    with httpx.Client(transport=httpx.MockTransport(denied)) as client:
        with pytest.raises(RuntimeError):
            request_json("https://example.com", {}, client, lambda _: None)
    assert len(calls) == 1


def test_tool_enforces_plan():
    tool = make_jobs_tool(DemoJobs(), HiringRequest().model_dump(), {"titles": ["Analyst"], "location": "Austin", "days": 30})
    assert tool.invoke({"query": "unrelated"})["error"]
    assert tool.invoke({"query": "Analyst", "page": 3})["error"]


def test_salary_text_requires_explicit_currency_and_period():
    from scout.providers import parse_salary
    assert parse_salary("USD 80k - 100k per year")["salary_max"] == 100000
    assert parse_salary("USD 40 - 60 hourly")["period"] == "hour"
    assert parse_salary("$80,000 - $100,000") == {}
    assert parse_salary("USD 100k - 80k annually") == {}


def test_api_adapter_skips_malformed_records(monkeypatch, tmp_path):
    import scout.providers as providers
    monkeypatch.setenv("ADZUNA_APP_ID", "test")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test")
    monkeypatch.setattr(providers, "request_json", lambda *args: {"results": [None, {"id": 1}]})
    result = providers.JobsClient("adzuna", tmp_path).fetch("Analyst", "Austin", "us", 30)
    assert result["skipped"] == 2
    monkeypatch.setattr(providers, "request_json", lambda *args: [])
    with pytest.raises(RuntimeError, match="schema"):
        providers.JobsClient("adzuna", tmp_path).fetch("Analyst", "Austin", "us", 30)


def test_web_pause_resume_and_downloads(monkeypatch):
    from scout import web
    # Test doubles are injected explicitly; production routes always use live adapters.
    monkeypatch.setattr(web, "LiveBrain", DemoBrain)
    monkeypatch.setattr(web, "JobsClient", lambda provider: DemoJobs())
    app = web.app
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        start = client.post("/api/runs", json={"request": {"role": "Engineer", "location": "Texas"}}).json()
        assert start["status"] == "paused"
        url = f"/api/runs/{start['run_id']}/resume"
        final = client.post(url, json={"answers": {"role": "Software Engineer", "location": "Austin, Texas"}}).json()
        assert final["status"] == "complete"
        assert "# Talent Market Brief" in final["markdown"]
        assert client.post(url, json={"answers": {}}).status_code == 409
        assert client.post("/api/runs/missing/resume", json={"answers": {}}).status_code == 404


def test_web_rejects_synthetic_mode():
    from scout.web import app, StartRun
    assert StartRun(request=HiringRequest()).provider == "himalayas"
    with TestClient(app) as client:
        assert client.post("/api/runs", json={"request": {}, "demo": True}).status_code == 422
        assert 'name="demo"' not in client.get("/").text


def test_himalayas_normalization_cache_and_expiry(monkeypatch, tmp_path):
    import time
    import scout.providers as providers
    now = int(time.time())
    row = {"title": "Data Analyst", "companyName": "Example test employer", "guid": "https://himalayas.app/companies/test/jobs/analyst",
           "applicationLink": "https://himalayas.app/companies/test/jobs/analyst?utm_source=api",
           "pubDate": now - 86400, "expiryDate": now + 86400, "locationRestrictions": ["India"],
           "timezoneRestrictions": [5.5], "minSalary": 1000000, "maxSalary": 1500000, "currency": "INR",
           "salaryPeriod": "annual", "description": "SQL and Python"}
    calls = []
    def fake(url, params):
        calls.append(params)
        return {"jobs": [row, {**row, "expiryDate": now - 1}], "totalCount": 999}
    monkeypatch.setattr(providers, "request_json", fake)
    client = providers.JobsClient("himalayas", tmp_path)
    first = client.fetch("Data Analyst", "Bangalore", "in", 30)
    assert len(first["postings"]) == 1
    posting = first["postings"][0]
    assert posting["period"] == "year" and posting["currency"] == "INR"
    assert posting["date_basis"].startswith("last updated")
    assert posting["application_url"] == row["applicationLink"]
    assert posting["retrieved_at"]
    client.fetch("Data Analyst", "Bangalore", "in", 60)
    assert len(calls) == 1
    assert calls[0]["country"] == "IN"
