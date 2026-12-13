import argparse
import json
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langgraph.types import Command

from scout.analysis import markdown
from scout.graph import build_graph
from scout.llm import LiveBrain
from scout.models import HiringRequest
from scout.providers import JobsClient


def save_run(state, directory):
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    for filename, value in [("brief.json", state["brief"]), ("questions.json", state["conversation"]),
                            ("evidence.json", {"postings": state["postings"], "analyses": state["analyses"], "searches": state["searches"]})]:
        (path / filename).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    (path / "brief.md").write_text(markdown(state["brief"]), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description="Evidence-backed talent market scout")
    parser.add_argument("--role", default="")
    parser.add_argument("--location", default="")
    parser.add_argument("--country", default="us", choices=["us", "gb", "in", "ca", "au"])
    parser.add_argument("--currency", default="USD", choices=["USD", "GBP", "INR", "CAD", "AUD"])
    parser.add_argument("--work-mode", default="any", choices=["remote", "onsite", "hybrid", "any"])
    parser.add_argument("--seniority", default="")
    parser.add_argument("--provider", default="himalayas", choices=["himalayas", "remotive", "adzuna"])
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--output", default="output/run")
    parser.add_argument("--approve-plan", action="store_true")
    args = parser.parse_args()
    load_dotenv(args.env_file, override=False)
    request = HiringRequest(role=args.role, location=args.location, country=args.country,
                            currency=args.currency, work_mode=args.work_mode, seniority=args.seniority)
    try:
        graph = build_graph(LiveBrain(), JobsClient(args.provider), approve_plan=args.approve_plan)
        config = {"configurable": {"thread_id": str(uuid4())}, "recursion_limit": 60}
        state = graph.invoke({"request": request.model_dump()}, config)
        while state.get("__interrupt__"):
            payload = state["__interrupt__"][0].value
            if payload["kind"] == "clarification":
                answers = {q["field"]: input(q["question"] + " ") for q in payload["questions"]}
            else:
                print(json.dumps(payload["plan"], indent=2))
                raw = input("Enter yes to approve or an edited plan as JSON: ")
                try:
                    answers = True if raw.lower() in ("yes", "y") else json.loads(raw)
                except ValueError:
                    answers = False
            state = graph.invoke(Command(resume=answers), config)
        save_run(state, args.output)
        print(markdown(state["brief"]))
        print(f"Saved artifacts to {Path(args.output).resolve()}")
    except (ValueError, RuntimeError):
        parser.exit(1, "Run failed: check configuration, provider availability and input values. No secrets logged.\n")


if __name__ == "__main__":
    main()
