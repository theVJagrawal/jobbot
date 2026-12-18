from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


def _norm(text: str) -> str:
    """Lowercase and squash punctuation/spaces, for repost matching."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


@dataclass
class Job:
    """One job posting, the same shape for every source (LinkedIn, Naukri, ...)."""

    source: str                 # "linkedin", "greenhouse", ...
    source_id: str              # id inside that source
    title: str
    company: str
    location: str
    url: str

    posted_text: str = ""                 # "12 minutes ago" as shown by the site
    posted_minutes_ago: Optional[int] = None
    posted_date: str = ""                 # "2026-12-15" if the site gives one
    work_type: str = ""                   # "remote" / "hybrid" / "onsite" when known

    # Filled by Source.enrich() when the source has a detail page.
    description: str = ""
    seniority: str = ""
    employment_type: str = ""
    applicants: str = ""                  # "Be among the first 25 applicants"
    details_loaded: bool = False

    # Filled by the filters / runner.
    exp_label: str = ""                   # "2-4 yrs", "3+ yrs", "?"
    extra_locations: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        """Globally unique id across sources, used by the seen-jobs store."""
        return f"{self.source}:{self.source_id}"

    @property
    def repost_key(self) -> str:
        """Same title at the same company = same job, even with a new id."""
        return f"{_norm(self.title)}|{_norm(self.company)}"
