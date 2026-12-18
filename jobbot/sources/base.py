from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import requests

from jobbot.models import Job


class Source(ABC):
    """
    One job site. To add a site (Naukri, Greenhouse, Lever, ...):

      1. Create jobbot/sources/<name>.py with a subclass of Source.
      2. Implement search() -> list[Job]. Return cheap "card" data.
      3. If the site has a separate job page with the description,
         implement enrich(job) to fill job.description (and set
         job.details_loaded = True). Otherwise leave the default.
      4. Register the class in jobbot/sources/__init__.py.
      5. Add a block under `sources:` in config.yaml with enabled: true.

    The runner does de-duplication, filtering and emailing for you.
    """

    name: str = "base"

    def __init__(self, source_cfg: dict[str, Any], search_cfg: dict[str, Any], session: requests.Session):
        self.cfg = source_cfg or {}
        self.search_cfg = search_cfg
        self.session = session

    @abstractmethod
    def search(self) -> list[Job]:
        """Return recent postings (title, company, location, url at minimum)."""

    def needs_details(self) -> bool:
        """True if enrich() must succeed before a job can be judged (it downloads the JD)."""
        return False

    def enrich(self, job: Job) -> None:
        """Load the full description for one job. Default: nothing to load."""
        job.details_loaded = bool(job.description)
