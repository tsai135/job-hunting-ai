"""Post-search LLM insights for ranked job matches."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

DEFAULT_MODEL = os.getenv("OPENAI_MATCH_MODEL", "gpt-4o-mini")

SYSTEM_PROMPT = (
    "You write concise, structured job-match insights for a candidate. "
    "Use only the resume evidence provided. Never invent skills, employers, "
    "or experiences the candidate does not have.\n\n"
    "For each job, return:\n"
    "- fit_summary: 1-2 concise sentences on why they fit or where they stretch.\n"
    "- strengths: 2-4 concrete matching skills or experiences from the resume.\n"
    "- skill_gaps: 0-4 required or preferred skills from the posting that are "
    "missing from the resume.\n"
    "- tailoring_tip: 1 specific, actionable suggestion for the resume or application.\n\n"
    "Live Adzuna listings often have empty job_skills. When job_skills is empty, "
    "infer required and preferred skills from the job title and description, then "
    "compare those inferred requirements to the candidate's resume_skills. "
    "job_id in each analysis must match the provided job id exactly."
)

ANALYSIS_FIELDS = ("fit_summary", "strengths", "skill_gaps", "tailoring_tip")


class JobMatchAnalysis(BaseModel):
    job_id: str
    fit_summary: str = Field(
        description="1-2 concise sentences explaining why the candidate fits or where they stretch."
    )
    strengths: list[str] = Field(
        description="2-4 concrete matching skills or experiences from the resume."
    )
    skill_gaps: list[str] = Field(
        default_factory=list,
        description="0-4 required or preferred skills from the job posting missing from the resume.",
    )
    tailoring_tip: str = Field(
        description="1 specific, actionable suggestion for tailoring the resume or application."
    )


class MatchAnalysisBatch(BaseModel):
    analyses: list[JobMatchAnalysis]


def _candidate_payload(profile: dict[str, Any]) -> dict[str, Any]:
    skills = profile.get("resume_skills")
    if not isinstance(skills, list) or not skills:
        skills = profile.get("skills") or []
    return {
        "candidate_profile": profile.get("candidate_profile") or {},
        "experience_years": profile.get("experience_years", 0.0),
        "resume_skills": list(skills),
        "executive_summary": profile.get("executive_summary") or "",
    }


def _job_payload(match: dict[str, Any]) -> dict[str, Any]:
    job = match.get("job") if isinstance(match.get("job"), dict) else {}
    requirements = job.get("requirements") if isinstance(job.get("requirements"), dict) else {}
    description = str(job.get("description") or "")
    payload = {
        "id": str(job.get("id", "")),
        "title": job.get("title") or "",
        "company": job.get("company") or "",
        "description": description[:2500],
        "requirements": {
            "job_skills": requirements.get("job_skills") or [],
        },
        "score": match.get("score"),
    }
    if "job_seniority" in match:
        payload["job_seniority"] = match.get("job_seniority")
    elif job.get("seniority"):
        payload["job_seniority"] = job.get("seniority")
    return payload


def _analysis_dict(item: JobMatchAnalysis) -> dict[str, Any]:
    dumped = item.model_dump()
    return {field: dumped[field] for field in ANALYSIS_FIELDS}


def analyze_matches(
    profile: dict,
    matches: list[dict],
    *,
    client: OpenAI | None = None,
    model: str = DEFAULT_MODEL,
    max_matches: int = 10,
) -> list[dict]:
    """Attach structured LLM insights to ranked matches without mutating inputs."""
    if not matches:
        return []

    batch = matches[:max_matches]
    payload = {
        "candidate": _candidate_payload(profile),
        "jobs": [_job_payload(match) for match in batch],
    }

    openai_client = client or OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    completion = openai_client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload)},
        ],
        response_format=MatchAnalysisBatch,
    )

    message = completion.choices[0].message
    if message.refusal:
        raise ValueError(f"OpenAI refused to analyze matches: {message.refusal}")
    if message.parsed is None:
        raise ValueError("OpenAI did not return parsed match analyses.")

    by_job_id = {
        str(item.job_id): _analysis_dict(item) for item in message.parsed.analyses
    }

    annotated: list[dict] = []
    for index, match in enumerate(matches):
        updated = dict(match)
        if index >= max_matches:
            updated["analysis"] = None
        else:
            job = match.get("job") if isinstance(match.get("job"), dict) else {}
            updated["analysis"] = by_job_id.get(str(job.get("id", "")))
        annotated.append(updated)
    return annotated
