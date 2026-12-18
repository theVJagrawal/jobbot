from pathlib import Path

from jobbot.models import Job
from jobbot.sources.linkedin import minutes_ago, parse_job_html, parse_search_html

FIX = Path(__file__).parent / "fixtures"


def test_parse_search_cards():
    jobs = parse_search_html((FIX / "linkedin_search.html").read_text())
    assert [j.source_id for j in jobs] == ["4501420907", "4501419003", "4501422222"]

    first = jobs[0]
    assert first.title == "Java Backend Developer"
    assert first.company == "Acme Tech"
    assert first.location == "Bengaluru, Karnataka, India"
    assert first.url == "https://www.linkedin.com/jobs/view/4501420907/"
    assert first.posted_minutes_ago == 12
    assert first.posted_date == "2026-12-15"

    # Card without data-entity-urn: id comes from the link.
    assert jobs[2].title == "Software Engineer II"
    assert jobs[2].posted_minutes_ago == 0


def test_parse_job_detail():
    job = Job("linkedin", "4501420907", "Java Backend Developer", "Acme Tech", "Bengaluru", "u")
    parse_job_html((FIX / "linkedin_job.html").read_text(), job)
    assert "Spring Boot" in job.description
    assert job.seniority == "Mid-Senior level"
    assert job.employment_type == "Full-time"
    assert job.applicants == "Be among the first 25 applicants"
    assert job.details_loaded


def test_minutes_ago():
    assert minutes_ago("Just now") == 0
    assert minutes_ago("1 minute ago") == 1
    assert minutes_ago("2 hours ago") == 120
    assert minutes_ago("3 days ago") == 3 * 1440
    assert minutes_ago("") is None
