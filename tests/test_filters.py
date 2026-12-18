import pytest

from jobbot.config import load_config
from jobbot.experience import parse_experience
from jobbot.filters import JobFilter
from jobbot.models import Job


@pytest.mark.parametrize(
    "text, expected",
    [
        ("3-5 years of experience in Java", (3, 5)),
        ("Experience: 2 - 4 Years", (2, 4)),
        ("3 to 6 yrs of relevant experience", (3, 6)),
        ("4+ years of hands-on experience with Spring", (4, None)),
        ("Minimum 3 years of experience", (3, None)),
        ("at least 2 years experience in backend", (2, None)),
        ("5 years of experience", (5, None)),
        # Several numbers: the highest minimum is the real bar.
        ("3-5 years experience overall, 2+ years experience with Kafka", (3, 5)),
        # Company trivia without experience context is ignored.
        ("We were founded 12 years ago in Pune.", None),
        ("Great place to work", None),
        # Silly values are ignored.
        ("25+ years of industry experience as a company", None),
    ],
)
def test_parse_experience(text, expected):
    assert parse_experience(text) == expected


@pytest.mark.parametrize(
    "text, masters, bachelors",
    [
        # Classic big-tech wording: separate bars per degree.
        ("Bachelor's degree with 4+ years of experience, or Master's degree with 2+ years of experience",
         (2, None, "master"), (4, None, None)),
        ("B.Tech with 5+ years of experience or M.Tech with 3+ years", (3, None, "master"), (5, None, None)),
        ("PhD with 0 years, or Master's with 3 years of experience, or Bachelor's with 5 years of experience",
         (3, None, "master"), (5, None, None)),
        ("BE/B.Tech: 3-5 years of experience. Masters: 1-3 years of experience", (1, 3, "master"), (3, 5, None)),
        # Master's mentioned with the same bar: no change.
        ("Master's degree in CS. 5+ years of experience in Java", (5, None, "master"), (5, None, None)),
        # Bullets are separate clauses: a degree line doesn't tag the next bullet.
        ("• Master's preferred\n• 3-5 years of experience in Java", (3, 5, None), (3, 5, None)),
        # "Master Data" / "Scrum Master" are not degrees.
        ("Master Data Management team. 3-5 years of experience", (3, 5, None), (3, 5, None)),
        # No degree anywhere: unchanged behaviour.
        ("2 years of experience in Java", (2, None, None), (2, None, None)),
    ],
)
def test_degree_aware(text, masters, bachelors):
    from jobbot.experience import requirement
    assert requirement(text, "masters") == masters
    assert requirement(text, "bachelors") == bachelors


@pytest.fixture
def jf():
    cfg = load_config("config.yaml")
    return JobFilter(cfg["filters"])


def job(title, desc="", seniority=""):
    j = Job("linkedin", "1", title, "Co", "India", "u", description=desc, seniority=seniority)
    j.details_loaded = bool(desc)
    return j


def test_title_excludes(jf):
    assert not jf.title_ok(job("Lead Java Engineer"))[0]
    assert not jf.title_ok(job("Java Architect"))[0]
    assert not jf.title_ok(job("Frontend Developer (React)"))[0]
    assert not jf.title_ok(job("QA Automation - Java"))[0]
    assert jf.title_ok(job("Java Backend Developer"))[0]
    assert jf.title_ok(job("Software Engineer II"))[0]
    # Whole words only: "aqua" doesn't trip "qa", "leading" doesn't trip "lead".
    assert jf.title_ok(job("Backend Engineer, Aqua Payments"))[0]
    assert jf.title_ok(job("Backend Engineer at a leading fintech"))[0]


def test_title_must_be_backend(jf):
    for title in ("WCS Developer", "Senior Windchill Developer", "Full Stack Engineer", "DEVELOPER L4"):
        assert not jf.title_ok(job(title))[0], title
    for title in (
        "Software Engineer III Java, Spring, AWS",
        "Engineering-L2-Bengaluru-Associate-Software Engineering",
        "API Engineer",
        "Product Engineer - (II)",
        "Java Full Stack Developer",
        "SDE 2",
        "Product. Engineer - (II)",
        "Sr. Back-End Engineer",
    ):
        assert jf.title_ok(job(title))[0], title


def test_experience_window(jf):
    assert jf.evaluate(job("Java Developer", "3-5 years of experience in Java"))[0]
    assert jf.evaluate(job("Java Developer", "4-7 years of experience in Java"))[0]
    assert jf.evaluate(job("Java Developer", "2+ years of experience in Java"))[0]
    assert jf.evaluate(job("Java Developer", "0-2 years of experience in Java"))[0]
    ok, reason = jf.evaluate(job("Java Developer", "5-8 years of experience in Java"))
    assert not ok and "5-8" in reason
    ok, reason = jf.evaluate(job("Java Developer", "6+ years of experience in Java"))
    assert not ok and "6+" in reason
    ok, reason = jf.evaluate(job("Java Developer", "0-1 years of experience in Java"))
    assert not ok and "junior" in reason
    # 2-year roles are in range.
    for d in ("1-2 years of experience", "2 years of experience", "Minimum 2 years experience", "1+ years experience"):
        assert jf.evaluate(job("Java Developer", f"Java. {d}"))[0], d
    # Master's route brings a 5+ job into range (config degree: masters).
    j = job("Software Engineer", "Java. Bachelor's with 5+ years of experience or Master's with 3+ years")
    ok, _ = jf.evaluate(j)
    assert ok and j.exp_label == "3+ yrs (with Master's)"
    # No years in the JD: kept (keep_if_unknown: true).
    assert jf.evaluate(job("Java Developer", "Build services in Java and Spring Boot"))[0]


def test_must_mention_java(jf):
    ok, reason = jf.evaluate(job("Backend Engineer", "Node.js and TypeScript, 3-5 years experience"))
    assert not ok and "java" in reason
    # "javascript" must not count as java.
    ok, _ = jf.evaluate(job("Backend Engineer", "JavaScript, 3 years experience"))
    assert not ok
    assert jf.evaluate(job("Backend Engineer", "Spring Boot microservices, 3 years experience"))[0]
    # Description failed to load: don't drop on a missing mention.
    assert jf.evaluate(job("Backend Engineer"))[0]


def test_applicant_count():
    from jobbot.filters import applicant_count
    assert applicant_count("Be among the first 25 applicants") == 25
    assert applicant_count("31 applicants") == 31
    assert applicant_count("Over 200 applicants") == 201
    assert applicant_count("") is None


def test_max_applicants():
    cfg = load_config("config.yaml")["filters"]
    cfg["max_applicants"] = 100
    f = JobFilter(cfg)
    crowded = job("Java Developer", "java, 3 years experience")
    crowded.applicants = "Over 200 applicants"
    assert not f.evaluate(crowded)[0]
    early = job("Java Developer", "java, 3 years experience")
    early.applicants = "Be among the first 25 applicants"
    assert f.evaluate(early)[0]


def test_seniority_exclude(jf):
    assert not jf.evaluate(job("Java Developer", "java, 2 years experience", seniority="Internship"))[0]
    assert jf.evaluate(job("Java Developer", "java, 2 years experience", seniority="Mid-Senior level"))[0]
