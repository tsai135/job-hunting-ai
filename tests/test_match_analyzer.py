"""Offline unit tests for post-search match analysis."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from services.match_analyzer import (
    JobMatchAnalysis,
    MatchAnalysisBatch,
    SYSTEM_PROMPT,
    analyze_matches,
)


def _profile(**overrides):
    profile = {
        "candidate_profile": {
            "inferred_seniority": "Mid-level",
            "primary_domain": "Backend engineering",
            "career_trajectory": "Intern to engineer.",
        },
        "experience_years": 3.5,
        "resume_skills": ["Python", "Flask", "SQL"],
        "executive_summary": "Backend engineer with Flask and SQL experience.",
    }
    profile.update(overrides)
    return profile


def _match(job_id, title, *, job_skills=None, extra=None, **job_fields):
    job = {
        "id": job_id,
        "title": title,
        "company": "Acme",
        "description": job_fields.pop(
            "description", f"{title} using Python and SQL."
        ),
        "requirements": {"job_skills": job_skills if job_skills is not None else ["Python"]},
        **job_fields,
    }
    match = {
        "job": job,
        "score": 81.5,
        "skill_score": 0.7,
        "semantic_score": 0.8,
        "job_seniority": "mid",
        "original_score": 91.5,
        "seniority_penalty": 10,
    }
    if extra:
        match.update(extra)
    return match


def _client_returning(analyses: list[JobMatchAnalysis]) -> MagicMock:
    fake_client = MagicMock()
    fake_client.beta.chat.completions.parse.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    refusal=None,
                    parsed=MatchAnalysisBatch(analyses=analyses),
                )
            )
        ]
    )
    return fake_client


def test_empty_matches_does_not_call_openai():
    fake_client = MagicMock()

    result = analyze_matches(_profile(), [], client=fake_client)

    assert result == []
    fake_client.beta.chat.completions.parse.assert_not_called()


def test_batch_analysis_maps_by_job_id_and_preserves_keys():
    matches = [
        _match("job-1", "Python Engineer"),
        _match("job-2", "Data Engineer"),
    ]
    analyses = [
        JobMatchAnalysis(
            job_id="job-2",
            fit_summary="Strong SQL overlap with data pipelines.",
            strengths=["SQL", "Python"],
            skill_gaps=["Spark"],
            tailoring_tip="Lead with warehouse projects.",
        ),
        JobMatchAnalysis(
            job_id="job-1",
            fit_summary="Flask experience maps to the API role.",
            strengths=["Python", "Flask"],
            skill_gaps=["Kubernetes"],
            tailoring_tip="Quantify API latency work.",
        ),
    ]
    fake_client = _client_returning(analyses)

    result = analyze_matches(_profile(), matches, client=fake_client)

    fake_client.beta.chat.completions.parse.assert_called_once()
    assert [item["job"]["id"] for item in result] == ["job-1", "job-2"]
    assert result[0]["analysis"]["fit_summary"].startswith("Flask")
    assert result[1]["analysis"]["skill_gaps"] == ["Spark"]
    for original, updated in zip(matches, result):
        for key, value in original.items():
            assert updated[key] == value
        assert set(updated["analysis"]) == {
            "fit_summary",
            "strengths",
            "skill_gaps",
            "tailoring_tip",
        }
        json.dumps(updated)


def test_empty_adzuna_job_skills_asks_model_to_infer_from_text():
    matches = [
        _match(
            "adzuna-9",
            "Machine Learning Engineer",
            job_skills=[],
            description="Train ranking models in PyTorch and deploy on AWS.",
        )
    ]
    fake_client = _client_returning(
        [
            JobMatchAnalysis(
                job_id="adzuna-9",
                fit_summary="Python background is a start; ML stack is a stretch.",
                strengths=["Python"],
                skill_gaps=["PyTorch", "AWS"],
                tailoring_tip="Call out any model evaluation work.",
            )
        ]
    )

    analyze_matches(_profile(), matches, client=fake_client)

    kwargs = fake_client.beta.chat.completions.parse.call_args.kwargs
    assert "empty job_skills" in SYSTEM_PROMPT
    assert "title and description" in SYSTEM_PROMPT
    user_payload = json.loads(kwargs["messages"][1]["content"])
    assert user_payload["jobs"][0]["requirements"]["job_skills"] == []
    assert "PyTorch" in user_payload["jobs"][0]["description"]


def test_missing_job_id_sets_analysis_none():
    matches = [
        _match("kept", "Python Engineer"),
        _match("missing", "Frontend Engineer"),
    ]
    fake_client = _client_returning(
        [
            JobMatchAnalysis(
                job_id="kept",
                fit_summary="Python is a direct match.",
                strengths=["Python", "Flask"],
                skill_gaps=[],
                tailoring_tip="Mention Flask APIs in the summary.",
            )
        ]
    )

    result = analyze_matches(_profile(), matches, client=fake_client)

    assert result[0]["analysis"]["tailoring_tip"]
    assert result[1]["analysis"] is None
    assert result[1]["score"] == 81.5
    json.dumps(result)


def test_profile_falls_back_to_skills_when_resume_skills_missing():
    profile = {
        "candidate_profile": {"inferred_seniority": "Junior"},
        "experience_years": 1,
        "skills": ["Python", "CSS"],
        "executive_summary": "Junior developer.",
    }
    fake_client = _client_returning(
        [
            JobMatchAnalysis(
                job_id="job001",
                fit_summary="Python covers the backend listing.",
                strengths=["Python"],
                skill_gaps=["SQL"],
                tailoring_tip="Add a backend project bullet.",
            )
        ]
    )

    analyze_matches(profile, [_match("job001", "Python Developer")], client=fake_client)

    user_payload = json.loads(
        fake_client.beta.chat.completions.parse.call_args.kwargs["messages"][1]["content"]
    )
    assert user_payload["candidate"]["resume_skills"] == ["Python", "CSS"]
    assert "resume_skills" not in profile
