"""Opt-in live integration probe. Uses env file path, never prints credentials."""
import argparse
import json

from dotenv import load_dotenv
from langgraph.types import Command

from scout.cli import save_run
from scout.graph import build_graph
from scout.llm import LiveBrain
from scout.models import HiringRequest
from scout.providers import JobsClient

parser = argparse.ArgumentParser()
parser.add_argument("--env-file", default=".env")
parser.add_argument("--only", choices=["clear", "ambiguous"])
args = parser.parse_args()
load_dotenv(args.env_file)


def invoke_with_progress(graph, value, config):
    for update in graph.stream(value, config, stream_mode="updates"):
        for node, changes in update.items():
            if node == "__interrupt__":
                print("Paused for clarification", flush=True)
            elif isinstance(changes, dict):
                print(json.dumps({"node": node, **{k: len(changes[k]) for k in ("postings", "analyses") if k in changes}}), flush=True)
    snapshot = graph.get_state(config)
    state = dict(snapshot.values)
    if snapshot.interrupts:
        state["__interrupt__"] = snapshot.interrupts
    return state


for name, request in [
    ("clear", HiringRequest(role="Data Analyst", location="Bangalore", country="in", currency="INR", work_mode="remote")),
    ("ambiguous", HiringRequest(role="Engineer", location="Texas", work_mode="remote")),
]:
    if args.only and name != args.only:
        continue
    graph = build_graph(LiveBrain(), JobsClient())
    config = {"configurable": {"thread_id": name}, "recursion_limit": 60}
    state = invoke_with_progress(graph, {"request": request.model_dump()}, config)
    if state.get("__interrupt__"):
        # Scripted sample answers, not a claim that a real user entered them.
        state = invoke_with_progress(graph, Command(resume={"role": "Software Engineer", "location": "Austin, Texas"}), config)
    save_run(state, "samples/" + name)
    print(json.dumps({"sample": name, "retrieved": len(state["postings"]), "analyzed": len(state["analyses"]),
                      "relevant": state["brief"]["metrics"]["relevant_postings"], "notes": state["notes"]}))
    if not state["postings"] or not state["analyses"]:
        raise SystemExit("Live sample did not verify retrieval and analysis; inspect run notes")
