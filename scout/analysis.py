"""Evidence validation and reproducible market statistics."""
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

from scout.models import Brief, Insight, Outlook, Recommendations


def dedupe(postings):
    ids, urls, fingerprints, result = set(), set(), set(), []
    for p in postings:
        fingerprint = tuple(re.sub(r"\W+", " ", p[k]).strip().lower() for k in ("title", "employer", "location"))
        url = p["url"].split("?")[0].rstrip("/")
        if p["id"] in ids or url in urls or fingerprint in fingerprints:
            continue
        ids.add(p["id"])
        urls.add(url)
        fingerprints.add(fingerprint)
        result.append(p)
    return result


def batches(postings, max_count=5, max_chars=18000):
    batch, size = [], 0
    for p in postings:
        length = len(str(p))
        if batch and (len(batch) >= max_count or size + length > max_chars):
            yield batch
            batch, size = [], 0
        batch.append(p)
        size += length
    if batch:
        yield batch


def normalize_skill(skill):
    value = re.sub(r"\s+", " ", skill.strip()).lower()
    return {"postgres": "PostgreSQL", "postgresql": "PostgreSQL", "python": "Python",
            "sql": "SQL", "js": "JavaScript", "javascript": "JavaScript",
            "amazon web services": "AWS", "aws": "AWS", "powerbi": "Power BI", "power bi": "Power BI",
            "excel": "Excel", "ms excel": "Excel", "microsoft excel": "Excel", "advanced excel": "Excel",
            "tableau": "Tableau", "data modelling": "Data Modeling", "data modeling": "Data Modeling"}.get(value, value)


def annual_salary(p, currency):
    """No exchange-rate guesses, predicted salaries or ambiguous free-text parsing."""
    if p.get("predicted_salary") or p.get("currency") != currency:
        return None
    lo, hi = p.get("salary_min"), p.get("salary_max")
    factor = {"hour": 2080, "week": 52, "fortnight": 26, "month": 12, "year": 1}.get(p.get("period"))
    if lo is None or hi is None or lo <= 0 or hi < lo or factor is None:
        return None
    return ((lo + hi) / 2) * factor


def percentile(values, q):
    ordered = sorted(values)
    index = (len(ordered) - 1) * q
    lower = int(index)
    return ordered[lower] + (ordered[min(lower + 1, len(ordered) - 1)] - ordered[lower]) * (index - lower)


def confidence(n, coverage=1.0):
    return "High" if n >= 50 and coverage >= .7 else "Medium" if n >= 15 and coverage >= .3 else "Low"


def make_brief(state):
    request = state["request"]
    analyses = {a["posting_id"]: a for a in state["analyses"] if a["relevant"]}
    postings = [p for p in state["postings"] if p["id"] in analyses]
    ids = [p["id"] for p in postings]
    n = len(ids)
    pay = [(p["id"], annual_salary(p, request["currency"])) for p in postings]
    pay = [(i, v) for i, v in pay if v is not None]
    disclosed = [p["id"] for p in postings if not p.get("predicted_salary") and (p.get("salary_text") or p.get("salary_min") or p.get("salary_max"))]
    skills = defaultdict(list)
    for p in postings:
        for skill in {normalize_skill(s["skill"]) for s in analyses[p["id"]]["skills"]}:
            skills[skill].append(p["id"])
    skills = dict(sorted(skills.items(), key=lambda pair: (-len(pair[1]), pair[0])))
    employers = Counter(p["employer"] for p in postings)
    recent_ids = []
    for p in postings:
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(p["published"].replace("Z", "+00:00")).replace(tzinfo=timezone.utc)).days
            if 0 <= age <= 7:
                recent_ids.append(p["id"])
        except (ValueError, KeyError):
            pass
    salary = None
    if pay:
        values = [v for _, v in pay]
        salary = {"median": round(median(values), 2), "q1": round(percentile(values, .25), 2),
                  "q3": round(percentile(values, .75), 2), "currency": request["currency"], "period": "year",
                  "postings": len(pay), "method": "Linear quantiles of annualized advertised range midpoints"}
    metrics = {"relevant_postings": n, "retrieved_postings": len(state["postings"]),
               "employers": dict(employers.most_common(10)), "published_or_updated_last_7_days": len(recent_ids),
               "pay_disclosure_share": round(len(disclosed) / n, 4) if n else None,
               "normalized_pay_share": round(len(pay) / n, 4) if n else None,
               "salary": salary, "skills": {k: len(v) for k, v in skills.items()}}
    insights = [Insight(finding=f"The retrieved sample contains {n} relevant postings across {len(employers)} employers; this is not a total-market vacancy count.",
                        confidence=confidence(n), postings=n, evidence_ids=ids),
                Insight(finding=f"{len(recent_ids)} sampled postings were published or updated within the last seven days; see each source's date basis.",
                        confidence=confidence(len(recent_ids)), postings=len(recent_ids), evidence_ids=recent_ids),
                Insight(finding=f"{len(disclosed)} of {n} relevant postings disclose pay; {len(pay)} support comparable annual salary statistics.",
                        confidence=confidence(len(pay), len(pay) / n if n else 0), postings=len(disclosed), evidence_ids=disclosed)]
    for skill, evidence in list(skills.items())[:5]:
        insights.append(Insight(finding=f"{skill} appears explicitly in {len(evidence)} of {n} relevant postings.",
                                confidence=confidence(len(evidence)), postings=len(evidence), evidence_ids=evidence))
    if salary:
        insights.append(Insight(finding=f"Median advertised salary midpoint is {request['currency']} {salary['median']:,.0f}/year; middle 50% is {salary['q1']:,.0f}-{salary['q3']:,.0f}.",
                                confidence=confidence(len(pay), len(pay) / n), postings=len(pay), evidence_ids=[i for i, _ in pay]))
    notes = list(state.get("notes", [])) + [
        "Job postings measure advertised demand, not candidate supply or time-to-hire. Outlook is a low-confidence planning heuristic.",
        "Salary: hourly x 2,080; weekly x 52; fortnightly x 26; monthly x 12. No FX conversion. Exclude predictions, missing bounds and ambiguous text.",
        "Confidence: High requires >=50 supporting postings and >=70% coverage for pay; Medium >=15 and >=30%; otherwise Low. Provider selection bias remains.",
        "Matching employer/title/location and canonical URL duplicates collapse; this may merge separate openings.",
    ]
    if n < state["plan"]["target"]:
        notes.append("Target sample size not reached after at most two broadening retries; conclusions are directional.")
    if state["mode"] == "demo":
        notes.insert(0, "SYNTHETIC DEMO: generated test postings and deterministic model double, not market evidence.")
    label = "Hard to fill" if n >= 50 and len(employers) >= 20 else "Competitive"
    reason = ("Demand-side proxy: many distinct employers advertise this profile; candidate scarcity is unmeasured."
              if label == "Hard to fill" else "Provisional planning label: candidate supply is unmeasured; postings alone cannot establish hiring ease.")
    salary_band = (f"{request['currency']} {salary['q1']:,.0f}-{salary['q3']:,.0f}/year (sample midpoint IQR; validate before budgeting)"
                   if salary and len(pay) >= 5 else "Insufficient comparable disclosed pay; validate a salary band with additional employer data.")
    return Brief(summary=f"Found {n} relevant postings for {request['role']} in {request['location']} in the retrieved sample. "
                 f"{len(disclosed)} disclose pay; findings describe this provider sample and cannot establish candidate availability.",
        insights=insights, recommendations=Recommendations(job_title=request["role"], salary_band=salary_band, top_skills=list(skills)[:5]),
        hiring_outlook=Outlook(label=label, reason=reason), metrics=metrics,
        run_notes={"mode": state["mode"], "request": request, "conversation": state.get("conversation", []),
                   "searches": state.get("searches", []), "attempts": state["attempts"], "postings_analyzed": len(state["analyses"]),
                   "generated_at": datetime.now(timezone.utc).isoformat(), "assumptions": notes},
        sources=[{k: p.get(k, "") for k in ("id", "title", "employer", "location", "url", "published", "date_basis", "retrieved_at", "expires", "application_url", "source")} for p in postings])


def markdown(brief):
    b = Brief.model_validate(brief)
    lines = ["# Talent Market Brief", "", b.summary, "", "## Insights", ""]
    lines += [f"- **{i.confidence}** ({i.postings} postings): {i.finding}" for i in b.insights]
    lines += ["", "## Recommendations", "", f"- Title: {b.recommendations.job_title}",
              f"- Salary: {b.recommendations.salary_band}", f"- Skills: {', '.join(b.recommendations.top_skills) or 'Insufficient evidence'}",
              "", f"## Hiring outlook: {b.hiring_outlook.label}", "", b.hiring_outlook.reason,
              "", "## Run notes", "", f"Mode: {b.run_notes['mode']}. Search attempts: {b.run_notes['attempts']}."]
    lines += [f"- {note}" for note in b.run_notes["assumptions"]]
    for turn in b.run_notes["conversation"]:
        lines += [f"- Asked: {turn['questions']}", f"- Answered: {turn['answers']}"]
    lines += ["", "## Sources", ""]
    lines += [f"- [{p['id']}] {p['title']} — {p['employer']} ({p['source']}): {p['url']}" for p in b.sources]
    return "\n".join(lines) + "\n"
