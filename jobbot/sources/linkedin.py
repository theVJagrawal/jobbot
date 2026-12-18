"""
LinkedIn via its public, logged-out job pages (the same list you see in an
incognito window). No account or cookies are used.

Two endpoints:
  search:  /jobs-guest/jobs/api/seeMoreJobPostings/search  -> HTML <li> cards
  detail:  /jobs-guest/jobs/api/jobPosting/<id>            -> HTML job page

LinkedIn changes its markup from time to time. If a run logs "0 cards" for
every search, the selectors in parse_search_html() need updating.
"""
from __future__ import annotations

import logging
import re
import time

from bs4 import BeautifulSoup

from jobbot.http import polite_sleep
from jobbot.models import Job
from jobbot.sources.base import Source

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
VIEW_URL = "https://www.linkedin.com/jobs/view/{job_id}/"

# LinkedIn's workplace filter (f_WT).
WORK_TYPES = {"onsite": "1", "on-site": "1", "remote": "2", "hybrid": "3"}

_ID_FROM_URN = re.compile(r"jobPosting:(\d+)")
_ID_FROM_URL = re.compile(r"(?:/jobs/view/(?:[^/?]*-)?|currentJobId=)(\d{6,})")


# --------------------------------------------------------------------------
# Parsing (pure functions, easy to unit test with saved HTML)
# --------------------------------------------------------------------------

def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def minutes_ago(text: str) -> int | None:
    """'Just now' -> 0, '12 minutes ago' -> 12, '2 hours ago' -> 120, ..."""
    t = (text or "").lower().strip()
    if not t:
        return None
    if "just now" in t or "moment" in t:
        return 0
    m = re.search(r"(\d+)\s*(second|minute|min|hour|hr|day|week|month)", t)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    scale = {
        "second": 0, "minute": 1, "min": 1, "hour": 60, "hr": 60,
        "day": 1440, "week": 10080, "month": 43200,
    }[unit]
    return n * scale


def parse_search_html(html: str) -> list[Job]:
    """Turn one page of search results into Job cards."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[Job] = []

    for li in soup.find_all("li"):
        card = li.select_one("[data-entity-urn]") or li
        link = li.select_one("a.base-card__full-link, a[href*='/jobs/view/']")

        job_id = None
        urn = card.get("data-entity-urn", "") if card is not li else ""
        if m := _ID_FROM_URN.search(urn):
            job_id = m.group(1)
        elif link and (m := _ID_FROM_URL.search(link.get("href", ""))):
            job_id = m.group(1)
        if not job_id:
            continue

        title = _text(li.select_one(".base-search-card__title")) or _text(
            li.select_one("a.base-card__full-link .sr-only")
        )
        company = _text(li.select_one(".base-search-card__subtitle"))
        location = _text(li.select_one(".job-search-card__location"))
        time_tag = li.select_one("time")
        posted_text = _text(time_tag)

        if not title:
            continue

        jobs.append(
            Job(
                source="linkedin",
                source_id=job_id,
                title=title,
                company=company,
                location=location,
                # Clean link without tracking params.
                url=VIEW_URL.format(job_id=job_id),
                posted_text=posted_text,
                posted_minutes_ago=minutes_ago(posted_text),
                posted_date=time_tag.get("datetime", "") if time_tag else "",
            )
        )
    return jobs


def parse_job_html(html: str, job: Job) -> None:
    """Fill description / seniority / applicants from a job detail page."""
    soup = BeautifulSoup(html, "html.parser")

    desc = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
    job.description = desc.get_text("\n", strip=True) if desc else ""

    for item in soup.select(".description__job-criteria-item"):
        label = _text(item.select_one(".description__job-criteria-subheader")).lower()
        value = _text(item.select_one(".description__job-criteria-text"))
        if "seniority" in label:
            job.seniority = value
        elif "employment" in label:
            job.employment_type = value

    applicants = soup.select_one(".num-applicants__caption")
    job.applicants = _text(applicants)
    job.details_loaded = bool(job.description)


# --------------------------------------------------------------------------
# Source
# --------------------------------------------------------------------------

class LinkedInSource(Source):
    name = "linkedin"

    def search(self) -> list[Job]:
        seconds = int(self.search_cfg["posted_within_minutes"]) * 60
        levels = self.cfg.get("experience_levels") or []
        max_pages = int(self.cfg.get("max_pages_per_search", 3))
        delay = float(self.cfg.get("request_delay_seconds", 2))

        found: list[Job] = []
        for keyword in self.search_cfg["keywords"]:
            for loc in self.search_cfg["locations"]:
                work_type = str(loc.get("work_type") or "").lower()
                where = f"{loc['name']} ({work_type})" if work_type else loc["name"]
                pages = int(loc.get("max_pages") or max_pages)
                start = 0
                for page in range(pages):
                    params = {
                        "keywords": keyword,
                        "location": loc["name"],
                        "f_TPR": f"r{seconds}",
                        "start": start,
                    }
                    if loc.get("geo_id"):
                        params["geoId"] = loc["geo_id"]
                    if levels:
                        params["f_E"] = ",".join(str(x) for x in levels)
                    if work_type in WORK_TYPES:
                        params["f_WT"] = WORK_TYPES[work_type]

                    try:
                        resp = self._get(SEARCH_URL, params=params)
                    except Exception as exc:  # network error: skip this search
                        log.warning("linkedin search failed (%s / %s): %s", keyword, where, exc)
                        break

                    if resp.status_code != 200:
                        log.warning(
                            "linkedin search HTTP %s (%s / %s, page %d)",
                            resp.status_code, keyword, where, page,
                        )
                        break

                    cards = parse_search_html(resp.text)
                    log.info("linkedin '%s' / %s page %d: %d cards", keyword, where, page, len(cards))
                    if not cards:
                        break
                    if work_type:
                        for c in cards:
                            c.work_type = work_type
                    found.extend(cards)
                    start += len(cards)
                    polite_sleep(delay)
        return found

    def _get(self, url: str, params: dict | None = None):
        """GET with one long cool-down retry when LinkedIn says 429 (too many requests)."""
        resp = self.session.get(url, params=params, timeout=20)
        if resp.status_code == 429:
            wait = float(self.cfg.get("rate_limit_wait_seconds", 45))
            log.warning("linkedin 429, cooling down %.0fs and retrying once", wait)
            time.sleep(wait)
            resp = self.session.get(url, params=params, timeout=20)
        return resp

    def needs_details(self) -> bool:
        return bool(self.cfg.get("fetch_details", True))

    def enrich(self, job: Job) -> None:
        if not self.needs_details():
            return
        try:
            resp = self._get(DETAIL_URL.format(job_id=job.source_id))
        except Exception as exc:
            log.warning("linkedin detail failed for %s: %s", job.source_id, exc)
            return
        if resp.status_code == 200:
            parse_job_html(resp.text, job)
        else:
            log.warning("linkedin detail HTTP %s for %s", resp.status_code, job.source_id)
        polite_sleep(float(self.cfg.get("request_delay_seconds", 2)))
