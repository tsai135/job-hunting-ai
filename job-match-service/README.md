# Job Matching Microservice

## 1. Overview

A Flask API that matches candidate resumes with job postings using ChromaDB embeddings, semantic similarity, and skill-based scoring.

The service receives a parsed resume JSON object and a list of job postings, generates embeddings, calculates matching scores, and returns the top 20 jobs ranked by relevance.

### Matching Approach

The service combines two matching methods:

- **Skill Matching (40%):** Measures the overlap between candidate skills and required job skills.
- **Semantic Matching (60%):** Uses ChromaDB embeddings and cosine distance to measure similarity between candidate profiles and job descriptions.

If a job posting has no required skills, semantic matching is used alone.

## 2. Running the Service

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the Flask application:

```bash
python app.py
```

**Local URL:** http://127.0.0.1:3117

## 3. API Endpoints

### GET /

Displays the microservice homepage and confirms that the service is running.

### POST /match

Receives a parsed resume and a list of job postings.

**Request Format:**

- `resume`: A parsed resume JSON object.
- `jobs`: A non-empty list of job posting objects.

**Example Request:**

```json
{
    "resume": {
        "resume_skills": [
            "Python",
            "JavaScript",
            "Flask",
            "SQL",
            "Git"
        ],
        "ideal_job_description": "Seeking a junior software developer role focused on backend development, REST APIs, and database management.",
        "candidate_profile": {
            "inferred_seniority": "Junior",
            "primary_domain": "Software Development",
            "career_trajectory": "Backend Development"
        },
        "executive_summary": "Aspiring software developer with experience in programming, web development, and database management.",
        "core_competencies": {
            "technical_skills": [
                "Python",
                "JavaScript",
                "SQL"
            ],
            "domain_knowledge": [
                "Software Development",
                "Backend Development"
            ],
            "tools_and_frameworks": [
                "Flask",
                "Git"
            ]
        },
        "professional_experience": [],
        "academic_and_project_portfolio": [
            {
                "project_name": "Job Matching Application",
                "description": "Developed a web application for matching resumes with job postings.",
                "technologies": [
                    "Python",
                    "Flask",
                    "JavaScript"
                ]
            }
        ],
        "total_years_experience": 0
    },
    "jobs": [
        {
            "id": "job-001",
            "title": "Python Developer",
            "description": "Develop backend applications, build REST APIs, and work with relational databases using Python and Flask.",
            "company": "Tech Company",
            "location": "Remote",
            "url": "https://example.com/jobs/001",
            "requirements": {
                "job_skills": [
                    "Python",
                    "Flask",
                    "SQL",
                    "REST APIs",
                    "Git"
                ]
            }
        }
    ]
}
```

**Successful Response (200):**

Returns a JSON array of matching jobs, sorted by final score in descending order.

```json
[
    {
        "job_posting": {
            "id": "job-001",
            "title": "Python Developer",
            "company": "Tech Company"
        },
        "skill_score": 0.67,
        "semantic_score": 0.85,
        "final_score": 0.778
    }
]
```

**Error Responses:**

| Status Code | Description |
|---|---|
| 400 | Invalid request format or missing/invalid resume or job data. |

## 4. Scoring and Ranking

**Skill Score**

Measures the ratio of matching candidate skills to required job skills.

`Skill Score = Matching Skills / Required Job Skills`

**Semantic Score**

Measures similarity using cosine distance from ChromaDB.

`Semantic Score = max(0, 1 - Cosine Distance)`

**Final Score**

Combines both scores using weighted scoring.

`Final Score = (Skill Score × 0.4) + (Semantic Score × 0.6)`

If a job has no required skills, its final score uses semantic similarity alone.

The service returns the top 20 jobs ranked by final score.

## 5. Testing

With the Flask service running, open another terminal:

```bash
python test_match.py
```

This sends sample resume data and job postings to `POST /match` and displays the matching results.

**Storage:** Uses ChromaDB's in-memory `EphemeralClient`. Job embeddings and temporary collections are deleted after each matching request. No persistent database is used.