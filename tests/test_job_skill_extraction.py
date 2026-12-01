"""Unit tests for Adzuna job-skill extraction."""

from services.job_data import extract_job_skills, search_jobs


def test_extracts_skills_mentioned_in_title_and_description():
    skills = extract_job_skills(
        "Senior Python Engineer",
        "Build Flask APIs with PostgreSQL, Docker, and AWS.",
    )

    assert skills == ["PostgreSQL", "AWS", "Docker", "Python", "Flask"]


def test_canonicalizes_aliases_and_strips_html():
    skills = extract_job_skills(
        "Frontend Engineer",
        "<p>React.js, JS, and Postgres. Amazon Web Services a plus.</p>",
    )

    assert "React" in skills
    assert "JavaScript" in skills
    assert "PostgreSQL" in skills
    assert "AWS" in skills
    assert "React.js" not in skills
    assert "JS" not in skills


def test_does_not_invent_unmentioned_skills():
    skills = extract_job_skills("Office Manager", "Schedule meetings and order supplies.")

    assert skills == []


def test_search_jobs_live_payload_uses_extracted_skills(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")

    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "results": [
                    {
                        "id": 99,
                        "title": "Python Developer",
                        "description": "Work with Flask and SQL.",
                        "company": {"display_name": "Acme"},
                        "location": {"display_name": "Remote"},
                        "redirect_url": "https://example.com/job/99",
                    }
                ]
            }

    monkeypatch.setattr("services.job_data.requests.get", lambda *a, **k: FakeResponse())

    jobs = search_jobs({}, {"role": "Python Developer", "location": "Remote"})

    assert jobs[0]["requirements"]["job_skills"] == ["Python", "Flask", "SQL"]
    assert jobs[0]["url"] == "https://example.com/job/99"
    assert jobs[0]["redirect_url"] == "https://example.com/job/99"
