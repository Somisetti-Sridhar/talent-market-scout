"""Retry only missing LLM analyses in an existing real-data sample."""
import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from scout.analysis import make_brief
from scout.cli import save_run
from scout.llm import LiveBrain

parser = argparse.ArgumentParser()
parser.add_argument("sample", choices=["clear", "ambiguous"])
parser.add_argument("--env-file", default=".env")
args = parser.parse_args()
load_dotenv(args.env_file)
folder = Path("samples") / args.sample
brief = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
evidence = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
assert brief["run_notes"]["mode"] == "live"
known = {a["posting_id"] for a in evidence["analyses"]}
brain = LiveBrain()
recovered = 0
for posting in evidence["postings"]:
    if posting["id"] in known:
        continue
    analysis = brain.analyze(brief["run_notes"]["request"], [posting])
    assert len(analysis.jobs) == 1 and analysis.jobs[0].posting_id == posting["id"]
    result = analysis.jobs[0]
    text = posting["title"] + " " + posting["description"]
    result.skills = [s for s in result.skills if s.quote in text and s.skill.lower() in s.quote.lower()]
    evidence["analyses"].append(result.model_dump())
    recovered += 1
    print(f"Recovered missing analysis {recovered}", flush=True)
state = {"request": brief["run_notes"]["request"], "conversation": brief["run_notes"]["conversation"],
         "plan": evidence["searches"][-1]["plan"], "attempts": brief["run_notes"]["attempts"],
         "postings": evidence["postings"], "analyses": evidence["analyses"], "searches": evidence["searches"],
         "notes": ["Earlier attempt: " + n if n.startswith("Analysis failed") else n for n in brief["run_notes"]["assumptions"]]
                  + ([f"Recovered {recovered} previously failed posting analyses in individual real LLM calls; all retrieved postings now analyzed."] if recovered else []), "mode": "live"}
assert len(state["postings"]) == len(state["analyses"])
state["brief"] = make_brief(state).model_dump()
state["brief"]["run_notes"]["assumptions"] = list(dict.fromkeys(state["brief"]["run_notes"]["assumptions"]))
save_run(state, folder)
print(json.dumps({"sample": args.sample, "analyzed": len(state["analyses"]),
                  "relevant": state["brief"]["metrics"]["relevant_postings"], "recovered": recovered}), flush=True)
