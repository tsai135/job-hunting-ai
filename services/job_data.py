
"""Retrieve real job postings from Adzuna for the matching pipeline."""

import os
import re
from html import unescape

import requests
from dotenv import load_dotenv

load_dotenv()  # Read .env from the project directory (if present).

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")

# (canonical name, match patterns). Longer aliases are checked first so
# "Amazon Web Services" wins over a bare "AWS" collision and "Node.js"
# is not split into "Node".
_SKILL_PATTERNS: list[tuple[str, re.Pattern[str]]] = []


def _compile_skill_patterns() -> list[tuple[str, re.Pattern[str]]]:
    aliases: list[tuple[str, tuple[str, ...]]] = [
        ("Google Cloud", ("google cloud platform", "google cloud", r"\bgcp\b")),
        ("Machine Learning", ("machine learning",)),
        ("REST APIs", ("restful apis", "rest apis", r"\brest\b")),
        ("Node.js", ("node.js", "nodejs", r"\bnode\b")),
        ("React", ("react.js", "reactjs", r"\breact\b")),
        ("PostgreSQL", ("postgresql", r"\bpostgres\b")),
        ("JavaScript", ("javascript", r"\bjs\b")),
        ("TypeScript", ("typescript", r"\bts\b")),
        ("TensorFlow", ("tensorflow",)),
        ("PyTorch", ("pytorch",)),
        ("Kubernetes", ("kubernetes", r"\bk8s\b")),
        ("FastAPI", ("fastapi",)),
        ("GraphQL", ("graphql",)),
        ("MongoDB", ("mongodb",)),
        ("Power BI", ("power bi", "powerbi")),
        ("C++", (r"c\+\+",)),
        ("C#", (r"c#", "csharp")),
        ("AWS", ("amazon web services", r"\baws\b")),
        ("Azure", (r"\bazure\b",)),
        ("Docker", (r"\bdocker\b",)),
        ("Python", (r"\bpython\b",)),
        ("Django", (r"\bdjango\b",)),
        ("Flask", (r"\bflask\b",)),
        ("Spring", (r"\bspring\b",)),
        ("Angular", (r"\bangular\b",)),
        ("Vue", (r"\bvue(?:\.js|js)?\b",)),
        ("Java", (r"\bjava\b",)),
        ("Kotlin", (r"\bkotlin\b",)),
        ("Swift", (r"\bswift\b",)),
        ("Rust", (r"\brust\b",)),
        ("Ruby", (r"\bruby\b",)),
        ("Rails", (r"\brails\b",)),
        ("PHP", (r"\bphp\b",)),
        ("SQL", (r"\bsql\b",)),
        ("MySQL", (r"\bmysql\b",)),
        ("Redis", (r"\bredis\b",)),
        ("Kafka", (r"\bkafka\b",)),
        ("Spark", (r"\bspark\b",)),
        ("Hadoop", (r"\bhadoop\b",)),
        ("Pandas", (r"\bpandas\b",)),
        ("NumPy", (r"\bnumpy\b",)),
        ("Excel", (r"\bexcel\b",)),
        ("Tableau", (r"\btableau\b",)),
        ("Terraform", (r"\bterraform\b",)),
        ("Linux", (r"\blinux\b",)),
        ("Git", (r"\bgit\b",)),
        ("HTML", (r"\bhtml\b",)),
        ("CSS", (r"\bcss\b",)),
        ("Go", (r"\bgolang\b", r"\bgo lang\b")),
    ]
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for canonical, patterns in aliases:
        combined = "|".join(patterns)
        compiled.append(
            (canonical, re.compile(combined, re.IGNORECASE))
        )
    return compiled


_SKILL_PATTERNS = _compile_skill_patterns()


def _plain_text(value: str) -> str:
    text = unescape(value or "")
    text = _HTML_TAG_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def extract_job_skills(*parts: str) -> list[str]:
    """Pull canonical skills mentioned in Adzuna title/description text."""
    haystack = _plain_text(" ".join(part or "" for part in parts))
    if not haystack:
        return []

    found: list[str] = []
    seen: set[str] = set()
    for canonical, pattern in _SKILL_PATTERNS:
        if canonical.casefold() in seen:
            continue
        if pattern.search(haystack):
            seen.add(canonical.casefold())
            found.append(canonical)
    return found


class JobSearchError(RuntimeError):
    """Raised when Adzuna cannot return a usable job-search response."""


DEMO_JOBS = [
    {
        "id": "demo-python",
        "title": "Python Backend Developer",
        "description": "Build Flask APIs and data services using Python and SQL.",
        "company": "Demo Labs",
        "location": "Remote",
        "url": "https://example.com/jobs/demo-python",
        "redirect_url": "https://example.com/jobs/demo-python",
        "requirements": {
            "job_skills": ["Python", "Flask", "SQL"]
        },
    },
    {
        "id": "demo-software",
        "title": "Software Engineer",
        "description": "Develop reliable web applications and collaborate on product features.",
        "company": "Prototype Systems",
        "location": "Remote",
        "url": "https://example.com/jobs/demo-software",
        "redirect_url": "https://example.com/jobs/demo-software",
        "requirements": {
            "job_skills": ["Python", "JavaScript", "React"]
        },
    },
    {
        "id": "demo-data",
        "title": "Data Analyst",
        "description": "Use SQL and Python to analyze datasets and communicate insights.",
        "company": "Sample Analytics",
        "location": "New York",
        "url": "https://example.com/jobs/demo-data",
        "redirect_url": "https://example.com/jobs/demo-data",
        "requirements": {
            "job_skills": ["SQL", "Python"]
        },
    },
]


def search_jobs(profile: dict, preferences: dict) -> list[dict]:
    """Search Adzuna and return normalized job dictionaries.

    Each result has: id, title, description, company, location, url, and requirements.
    """
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        if os.getenv("JOB_SEARCH_DEMO", "1").lower() in {"1", "true", "yes"}:
            return DEMO_JOBS.copy()
        raise RuntimeError("Set ADZUNA_APP_ID and ADZUNA_APP_KEY in your .env file.")

    # Prefer the user's chosen role; fall back to Sheyar's resume schema.
    role = str(preferences.get("role") or "").strip()
    if not role:
        candidate = profile.get("candidate_profile") or {}
        if isinstance(candidate, dict):
            role = str(candidate.get("primary_domain") or "").strip()
    if not role:
        role = "Software Engineer"

    location = str(preferences.get("location") or "").strip()
    country = (os.getenv("ADZUNA_COUNTRY") or "us").strip().lower()
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"

    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": role,
        "results_per_page": 50,
    }
    if location:
        params["where"] = location

    try:
        response = requests.get(url, params=params, timeout=15)
    except requests.Timeout:
        raise JobSearchError("Adzuna request timed out.") from None
    except requests.RequestException:
        raise JobSearchError("Could not connect to Adzuna.") from None

    # Avoid raise_for_status(): its error message can include the API key in the URL.
    if not 200 <= response.status_code < 300:
        raise JobSearchError(f"Adzuna API returned HTTP {response.status_code}.")

    try:
        data = response.json()
    except ValueError:
        raise JobSearchError("Adzuna returned invalid JSON.") from None

    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise JobSearchError("Adzuna response is missing a results list.")

    jobs = []
    for item in data["results"]:
        if not isinstance(item, dict) or not item.get("title"):
            continue

        company = item.get("company") or {}
        job_location = item.get("location") or {}
        title = item["title"]
        description = item.get("description") or ""
        listing_url = item.get("redirect_url") or ""
        jobs.append({
            "id": str(item.get("id") or ""),
            "title": title,
            "description": description,
            "company": company.get("display_name", "") if isinstance(company, dict) else "",
            "location": job_location.get("display_name", "") if isinstance(job_location, dict) else "",
            "url": listing_url,
            "redirect_url": listing_url,
            "requirements": {
                "job_skills": extract_job_skills(title, description),
            },
        })

    return jobs
