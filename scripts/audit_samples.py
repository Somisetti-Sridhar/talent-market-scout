"""Fail delivery checks if main samples contain generated or unanalysed jobs."""
import json
from pathlib import Path
from urllib.parse import urlparse

from scout.models import Brief, Posting

for name in ("clear", "ambiguous"):
    folder = Path("samples") / name
    brief = Brief.model_validate_json((folder / "brief.json").read_text(encoding="utf-8"))
    evidence = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
    postings = {p["id"]: Posting.model_validate(p) for p in evidence["postings"]}
    analyses = evidence["analyses"]
    assert brief.run_notes["mode"] == "live"
    assert postings and len(postings) == len(analyses), "Incomplete analysis coverage"
    assert set(postings) == {a["posting_id"] for a in analyses}
    assert all(p.source == "Himalayas" and urlparse(p.url).hostname == "himalayas.app" for p in postings.values())
    assert all(not p.id.startswith("demo:") and p.retrieved_at for p in postings.values())
    relevant = {a["posting_id"] for a in analyses if a["relevant"]}
    assert brief.metrics["relevant_postings"] == len(relevant)
    assert relevant == {p["id"] for p in brief.sources}
    for insight in brief.insights:
        assert insight.postings == len(insight.evidence_ids)
        assert set(insight.evidence_ids) <= relevant
    for analysis in analyses:
        posting = postings[analysis["posting_id"]]
        for skill in analysis["skills"]:
            assert skill["quote"] in posting.title + " " + posting.description
    print(json.dumps({"sample": name, "real_postings": len(postings), "analyzed": len(analyses),
                      "relevant": len(relevant), "salary": brief.metrics["salary"], "audit": "PASS"}))
