from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from scout.analysis import batches, dedupe, make_brief
from scout.models import HiringRequest, ScoutState, SearchPlan
from scout.providers import make_jobs_tool


def clarification_questions(request):
    questions = []
    if request["role"].strip().lower() in ("", "engineer", "analyst", "developer", "manager", "any", "not sure"):
        questions.append({"field": "role", "question": "Which specific role or engineering discipline (e.g. Software Engineer)?"})
    if request["location"].strip().lower() in ("", "texas", "india", "usa", "us", "uk", "any", "not sure"):
        questions.append({"field": "location", "question": "Which city, or explicitly say statewide/countrywide (e.g. Austin, Texas or Texas statewide)?"})
    return questions


def build_graph(brain, client, *, demo=False, approve_plan=False, checkpointer=None):
    def intake(state):
        request = HiringRequest.model_validate(state["request"]).model_dump()
        return {"request": request, "questions": clarification_questions(request),
                "attempts": 0, "postings": [], "analyses": [], "notes": [], "searches": [],
                "conversation": [], "mode": "demo" if demo else "live"}

    def clarify(state):
        request = dict(state["request"])
        conversation = list(state["conversation"])
        questions = clarification_questions(request)
        # On replay LangGraph supplies previous resume values in call order.
        # All mutation is local until a valid response returns from the node.
        while questions:
            answers = interrupt({"kind": "clarification", "questions": questions})
            if not isinstance(answers, dict):
                answers = {}
            allowed = set(HiringRequest.model_fields)
            candidate = {**request, **{k: v for k, v in answers.items() if k in allowed}}
            try:
                request = HiringRequest.model_validate(candidate).model_dump()
            except ValueError:
                questions = [{"field": "role", "question": "Provide valid text values for role and location; use supported country/currency codes."}]
                continue
            conversation.append({"questions": questions, "answers": {k: v for k, v in answers.items() if k in allowed}})
            questions = clarification_questions(request)
        return {"request": request, "questions": [], "conversation": conversation}

    def plan(state):
        notes = list(state["notes"])
        try:
            value = brain.plan(state["request"], state["attempts"])
        except Exception:
            value = SearchPlan(titles=[state["request"]["role"]], location=state["request"]["location"])
            notes.append("LLM search planning failed; using requested title and bounded date broadening.")
        value.location = state["request"]["location"]
        value.days = 30 * (state["attempts"] + 1)
        return {"plan": value.model_dump(), "notes": notes}

    def approval(state):
        if approve_plan:
            while True:
                answer = interrupt({"kind": "plan_approval", "plan": state["plan"],
                                    "question": "Approve with true, or provide an edited SearchPlan object."})
                if answer is True:
                    return {}
                if isinstance(answer, dict):
                    try:
                        edited = SearchPlan.model_validate(answer)
                        # Changing geography requires a new hiring request.
                        edited.location = state["request"]["location"]
                        return {"plan": edited.model_dump()}
                    except ValueError:
                        pass
        return {}

    def fetch(state):
        notes = list(state["notes"])
        tool = make_jobs_tool(client, state["request"], state["plan"])
        try:
            results = brain.fetch(tool, state["plan"])
        except Exception:
            results = []
            notes.append("LLM tool selection failed; no fabricated results or silent provider fallback.")
        postings = list(state["postings"])
        searches = list(state["searches"])
        if not results:
            notes.append("Model issued no successful search calls this attempt.")
        for result in results:
            postings.extend(result.get("postings", []))
            searches.append({k: v for k, v in result.items() if k != "postings"} | {"returned": len(result.get("postings", [])), "plan": state["plan"]})
            if result.get("error"):
                notes.append(result["error"])
        if client.provider == "remotive":
            notes.append("Remotive covers remote listings only, delayed by 24h; results are not a city-wide or on-site market census. Source: https://remotive.com")
        if client.provider == "himalayas":
            notes.append("Himalayas supplies real remote job advertisements, filtered by country eligibility; this is not a city-wide/on-site market census. Source: https://himalayas.app")
            notes.append("Himalayas dates indicate last update, not original publication. Provider totals are estimates and are not used as relevant vacancy counts. Expired listings are excluded.")
        return {"postings": dedupe(postings)[:600], "searches": searches, "notes": list(dict.fromkeys(notes)), "attempts": state["attempts"] + 1}

    def analyze(state):
        existing = {a["posting_id"]: a for a in state["analyses"]}
        notes = list(state["notes"])
        pending = list(batches([p for p in state["postings"] if p["id"] not in existing]))
        while pending:
            batch = pending.pop(0)
            try:
                result = brain.analyze(state["request"], batch)
                lookup = {p["id"]: p for p in batch}
                returned = [a.posting_id for a in result.jobs]
                if len(returned) != len(set(returned)) or set(returned) != set(lookup):
                    raise ValueError("Mismatched analysis IDs")
                for item in result.jobs:
                    p = lookup[item.posting_id]
                    text = p["title"] + " " + p["description"]
                    verified = [s for s in item.skills if s.quote in text and s.skill.lower() in s.quote.lower()]
                    if len(verified) != len(item.skills):
                        notes.append("Rejected skill claims without matching verbatim evidence.")
                    item.skills = verified
                    existing[item.posting_id] = item.model_dump()
            except Exception:
                if len(batch) > 1:
                    middle = len(batch) // 2
                    pending[0:0] = [batch[:middle], batch[middle:]]
                    notes.append("Retried a failed analysis batch as smaller batches; no generated replacement data.")
                else:
                    notes.append("Analysis failed for one posting after bounded retries; excluded from findings.")
        return {"analyses": list(existing.values()), "notes": list(dict.fromkeys(notes))}

    def sufficient(state):
        count = sum(a["relevant"] for a in state["analyses"])
        return "brief" if count >= state["plan"]["target"] or state["attempts"] >= 3 else "plan"

    graph = StateGraph(ScoutState)
    for name, node in [("intake", intake), ("clarify", clarify), ("plan", plan), ("approval", approval),
                       ("fetch", fetch), ("analyze", analyze), ("brief", lambda s: {"brief": make_brief(s).model_dump()})]:
        graph.add_node(name, node)
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", lambda s: "clarify" if s["questions"] else "plan", ["clarify", "plan"])
    graph.add_edge("clarify", "plan")
    graph.add_edge("plan", "approval")
    graph.add_edge("approval", "fetch")
    graph.add_edge("fetch", "analyze")
    graph.add_conditional_edges("analyze", sufficient, ["plan", "brief"])
    graph.add_edge("brief", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver())
