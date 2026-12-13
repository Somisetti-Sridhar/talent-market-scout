"""Bounded jobs API adapters. Never include credential-bearing URLs in errors."""
import html
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from langchain_core.tools import tool
from pydantic import ValidationError

from scout.models import Posting


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def parse_salary(text):
    """Accept only explicit currency, range and period. A bare '$' is ambiguous."""
    text = text.upper().replace(",", "")
    currency = re.search(r"\b(USD|GBP|INR|CAD|AUD)\b", text)
    period = "hour" if re.search(r"\b(HOUR|HOURLY|HR)\b", text) else "month" if re.search(r"\b(MONTH|MONTHLY)\b", text) else "year" if re.search(r"\b(YEAR|YEARLY|ANNUAL|ANNUALLY|YR)\b", text) else None
    bounds = re.search(r"(\d+(?:\.\d+)?)\s*(K)?\s*(?:-|–|TO)\s*\$?\s*(\d+(?:\.\d+)?)\s*(K)?", text)
    if not currency or not period or not bounds:
        return {}
    lo = float(bounds[1]) * (1000 if bounds[2] else 1)
    hi = float(bounds[3]) * (1000 if bounds[4] else 1)
    if 0 < lo <= hi:
        return {"salary_min": lo, "salary_max": hi, "currency": currency[1], "period": period}
    return {}


def request_json(url, params, client=None, sleeper=time.sleep):
    """Three transport attempts; cap Retry-After and never retry ordinary 4xx."""
    for attempt in range(3):
        try:
            response = (client or httpx).get(url, params=params, timeout=25)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 2:
                    try:
                        delay = float(response.headers.get("Retry-After", 2 ** attempt))
                    except ValueError:
                        delay = 2 ** attempt
                    sleeper(max(0, min(delay, 10)))
                    continue
            response.raise_for_status()
            return response.json()
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt < 2:
                sleeper(2 ** attempt)
                continue
            raise RuntimeError("Jobs API unavailable after three attempts") from None
        except (httpx.HTTPStatusError, ValueError):
            raise RuntimeError("Jobs API rejected request or returned invalid JSON") from None
    raise RuntimeError("Jobs API unavailable")


class JobsClient:
    def __init__(self, provider="himalayas", cache_dir=Path(".cache")):
        self.provider = provider
        self.cache_dir = Path(cache_dir)

    def fetch(self, query: str, location: str, country: str, days: int, page: int = 1):
        if self.provider == "himalayas":
            return self.fetch_himalayas(query, location, country, days, page)
        if self.provider == "adzuna":
            if not os.getenv("ADZUNA_APP_ID") or not os.getenv("ADZUNA_APP_KEY"):
                raise RuntimeError("Adzuna requires ADZUNA_APP_ID and ADZUNA_APP_KEY")
            data = request_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", {
                "app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"],
                "what": query, "where": location, "max_days_old": days, "results_per_page": 50,
                "sort_by": "date",
            })
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                raise RuntimeError("Unexpected Adzuna response schema")
            rows = data["results"]
        else:
            # Remotive asks clients to fetch at most four times daily. Cache the
            # complete feed for six hours, and apply searches to that snapshot.
            path = self.cache_dir / "remotive.json"
            if path.exists() and time.time() - path.stat().st_mtime < 6 * 3600:
                data = json.loads(path.read_text(encoding="utf-8"))
            else:
                data = request_json("https://remotive.com/api/remote-jobs", {})
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), encoding="utf-8")
            if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
                raise RuntimeError("Unexpected Remotive response schema")
            words = re.sub(r"[^\w]+", " ", query.lower()).split()
            rows = [r for r in data["jobs"] if isinstance(r, dict) and all(w in re.sub(r"[^\w]+", " ", r.get("title", "").lower()).split() for w in words)]
            rows = rows[(page - 1) * 50:page * 50]
        jobs, skipped = [], 0
        for row in rows:
            try:
                if not isinstance(row, dict):
                    raise ValueError("Invalid posting")
                if self.provider == "adzuna":
                    job = Posting(id=f"adzuna:{row['id']}", title=clean(row["title"]),
                        employer=row.get("company", {}).get("display_name", "Unknown"),
                        location=row.get("location", {}).get("display_name", ""),
                        url=row["redirect_url"], published=row.get("created", ""),
                        description=clean(row.get("description", ""))[:6000], source="Adzuna",
                        salary_min=row.get("salary_min"), salary_max=row.get("salary_max"),
                        currency={"us":"USD","gb":"GBP","in":"INR","ca":"CAD","au":"AUD"}[country],
                        period="year", predicted_salary=str(row.get("salary_is_predicted", "0")) == "1")
                else:
                    job = Posting(id=f"remotive:{row['id']}", title=clean(row["title"]),
                        employer=row.get("company_name", "Unknown"), location=row.get("candidate_required_location", ""),
                        url=row["url"], published=row.get("publication_date", ""),
                        description=clean(row.get("description", ""))[:6000], source="Remotive", work_mode="remote",
                        salary_text=row.get("salary", "") or "", **parse_salary(row.get("salary", "") or ""))
                if job.published:
                    age = (datetime.now(timezone.utc) - datetime.fromisoformat(job.published.replace("Z", "+00:00")).replace(tzinfo=timezone.utc)).days
                    if age < 0 or age > days:
                        continue
                jobs.append(job.model_dump())
            except (KeyError, TypeError, ValueError, AttributeError, ValidationError):
                skipped += 1
        return {"postings": jobs, "skipped": skipped, "provider": self.provider}

    def fetch_himalayas(self, query, location, country, days, page):
        params = {"q": query, "page": page, "sort": "relevant"}
        if location.strip().lower() == "worldwide":
            params["worldwide"] = "true"
        else:
            params["country"] = country.upper()
        cache_key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
        path = self.cache_dir / f"himalayas-{cache_key}.json"
        if path.exists() and time.time() - path.stat().st_mtime < 3600:
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = request_json("https://himalayas.app/jobs/api/search", params)
            if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
                raise RuntimeError("Unexpected Himalayas response schema")
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise RuntimeError("Unexpected Himalayas response schema")
        collected = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        jobs, skipped = [], 0
        now = datetime.now(timezone.utc)
        for row in data["jobs"]:
            try:
                if not isinstance(row, dict):
                    raise ValueError("Invalid posting")
                date = datetime.fromtimestamp(row["pubDate"], timezone.utc)
                expiry = datetime.fromtimestamp(row["expiryDate"], timezone.utc)
                if expiry <= now or not 0 <= (now - date).days <= days:
                    continue
                zones = row.get("timezoneRestrictions") or []
                place = ", ".join(row.get("locationRestrictions") or []) or "Worldwide"
                if zones:
                    place += "; permitted UTC offsets: " + ", ".join(map(str, zones))
                period = {"hourly": "hour", "weekly": "week", "fortnightly": "fortnight", "monthly": "month", "annual": "year"}.get(row.get("salaryPeriod") or "annual")
                job = Posting(id="himalayas:" + row["guid"], title=clean(row["title"]),
                    employer=row["companyName"], location=place, url=row["guid"],
                    application_url=row["applicationLink"], published=date.isoformat(),
                    date_basis="last updated (not original publication)", retrieved_at=collected,
                    expires=expiry.isoformat(), description=clean(row.get("description", ""))[:6000],
                    source="Himalayas", work_mode="remote", salary_min=row.get("minSalary"), salary_max=row.get("maxSalary"),
                    currency=row.get("currency"), period=period)
                jobs.append(job.model_dump())
            except (KeyError, TypeError, ValueError, OverflowError):
                skipped += 1
        return {"postings": jobs, "skipped": skipped, "provider": "himalayas",
                "retrieved_at": collected, "provider_total_estimate": data.get("totalCount"),
                "api_query": params}


def make_jobs_tool(client, request, plan):
    @tool
    def search_jobs(query: str, page: int = 1) -> dict:
        """Fetch job postings for a planned title. Choose a title variant and page 1-2.

        Geography and date range are enforced by the approved search plan.
        """
        normalize = lambda value: re.sub(r"[^\w]+", " ", value.lower()).strip()
        titles = {normalize(title): title for title in plan["titles"]}
        if normalize(query) not in titles or page not in (1, 2):
            return {"postings": [], "error": "Query or page outside search plan"}
        query = titles[normalize(query)]
        try:
            return client.fetch(query, plan["location"], request["country"], plan["days"], page)
        except (RuntimeError, OSError, ValueError, TypeError):
            return {"postings": [], "error": "Jobs API failed; check provider configuration or retry later"}
    return search_jobs
