from __future__ import annotations

import re
from typing import Any

from jobbot.experience import label, requirement
from jobbot.models import Job


def _terms_regex(terms: list[str]) -> re.Pattern | None:
    """Whole-word, case-insensitive match for any of the terms."""
    terms = [t.strip() for t in terms if t and t.strip()]
    if not terms:
        return None
    alts = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    # Letters/digits may not touch the term on either side, so "java" never
    # matches "javascript" and "qa" never matches "aqua".
    return re.compile(rf"(?<![a-z0-9])(?:{alts})(?![a-z0-9])", re.I)


def _loose(text: str) -> str:
    """'Product. Engineer - (II)' -> 'product engineer ii', 'Back-End' -> 'back end'."""
    return re.sub(r"[^a-z0-9+#]+", " ", (text or "").lower()).strip()


def applicant_count(text: str) -> int | None:
    """'Be among the first 25 applicants' -> 25, '31 applicants' -> 31, 'Over 200' -> 201."""
    t = (text or "").lower()
    m = re.search(r"(\d[\d,]*)", t)
    if not m:
        return None
    n = int(m.group(1).replace(",", ""))
    return n + 1 if "over" in t else n


class JobFilter:
    """
    Two stages, so we only download job pages for plausible titles:
      title_ok(job)  -> cheap, uses the search card only
      evaluate(job)  -> full check after the description is loaded
    Both return (passed, reason).
    """

    def __init__(self, cfg: dict[str, Any]):
        self.exp = cfg["experience"]
        self.title_include = _terms_regex([_loose(t) for t in cfg.get("title_must_match_any", [])])
        self.title_exclude = _terms_regex(cfg["title_exclude"])
        self.must_mention = _terms_regex(cfg["must_mention_any"])
        self.seniority_exclude = {s.lower() for s in cfg["seniority_exclude"]}
        self.max_applicants = cfg.get("max_applicants")

    def title_ok(self, job: Job) -> tuple[bool, str]:
        if self.title_exclude and (m := self.title_exclude.search(job.title)):
            return False, f"title has '{m.group(0)}'"
        if self.title_include and not self.title_include.search(_loose(job.title)):
            return False, "title not backend/java"
        return True, ""

    def evaluate(self, job: Job) -> tuple[bool, str]:
        ok, reason = self.title_ok(job)
        if not ok:
            return ok, reason

        if job.seniority and job.seniority.lower() in self.seniority_exclude:
            return False, f"seniority '{job.seniority}'"

        if self.max_applicants is not None:
            count = applicant_count(job.applicants)
            if count is not None and count > int(self.max_applicants):
                return False, f"too many applicants ({job.applicants})"

        # Must mention Java/Spring somewhere. If the description couldn't be
        # loaded, only the title is checked, and a miss is let through
        # rather than silently dropped.
        if self.must_mention:
            haystack = f"{job.title}\n{job.description}"
            if not self.must_mention.search(haystack) and job.details_loaded:
                return False, "no java/spring mention"

        # Title first: recruiters often put the real bar there ("Java Dev (+5YOE)",
        # "Backend Engineer | 3-5 Yrs") while the JD has softer per-skill lines.
        # A title like "Senior Java Engineer (+5 YOE)" has no "experience" word,
        # so it's tagged to look like one for the context check.
        title_text = f"{job.title} (experience)" if job.title else ""
        req = requirement(f"{title_text}\n{job.description}", self.exp.get("degree", "bachelors"))
        job.exp_label = label(req)
        if req is None:
            if self.exp["keep_if_unknown"]:
                return True, ""
            return False, "experience not stated"

        lo, hi, _ = req
        if lo > self.exp["max_years"]:
            return False, f"needs {job.exp_label}"
        if hi is not None and hi < self.exp["min_years"]:
            return False, f"too junior ({job.exp_label})"
        return True, ""
