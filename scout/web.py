"""Local-only minimal UI. One in-memory graph/checkpointer per run."""
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict

from scout.analysis import markdown
from scout.graph import build_graph
from scout.llm import LiveBrain
from scout.models import HiringRequest
from scout.providers import JobsClient

load_dotenv(os.getenv("SCOUT_ENV_FILE", ".env"))
app = FastAPI(title="Talent Market Scout")
app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")
runs = {}
registry_lock = Lock()


class StartRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: HiringRequest
    provider: str = "himalayas"
    approve_plan: bool = False


class ResumeRun(BaseModel):
    answers: dict | bool


def response(run_id, state):
    if state.get("__interrupt__"):
        return {"run_id": run_id, "status": "paused", "pause": state["__interrupt__"][0].value}
    return {"run_id": run_id, "status": "complete", "brief": state["brief"], "markdown": markdown(state["brief"])}


@app.get("/", response_class=HTMLResponse)
def index():
    return (Path(__file__).with_name("index.html")).read_text(encoding="utf-8")


@app.post("/api/runs")
def start(data: StartRun):
    if data.provider not in ("himalayas", "remotive", "adzuna"):
        raise HTTPException(422, "Unsupported provider")
    run_id = str(uuid4())
    try:
        graph = build_graph(LiveBrain(), JobsClient(data.provider), approve_plan=data.approve_plan)
    except ValueError:
        raise HTTPException(400, "Configure LLM credentials on the server to research real postings") from None
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 60}
    with registry_lock:
        if len(runs) >= 100:
            raise HTTPException(503, "Local run limit reached; restart server")
        runs[run_id] = (graph, config, Lock())
    with runs[run_id][2]:
        state = graph.invoke({"request": data.request.model_dump()}, config)
    return response(run_id, state)


@app.post("/api/runs/{run_id}/resume")
def resume(run_id: str, data: ResumeRun):
    if run_id not in runs:
        raise HTTPException(404, "Unknown run or server restarted")
    graph, config, lock = runs[run_id]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "Run is already processing")
    try:
        if not graph.get_state(config).interrupts:
            raise HTTPException(409, "Run is not paused")
        state = graph.invoke(Command(resume=data.answers), config)
        return response(run_id, state)
    finally:
        lock.release()
