"""
One run:
  search every enabled source
  -> drop jobs already seen
  -> cheap title filter
  -> open the job page for the rest (description, seniority, applicants)
  -> full filter (Java/Spring mention, years of experience)
  -> merge reposts / multi-city copies
  -> email the new matches, newest first
  -> remember everything in data/seen_jobs.json
"""
from __future__ import annotations

import argparse
import logging
import smtplib
import sys
from collections import Counter
from pathlib import Path

from jobbot import notify
from jobbot.config import load_config
from jobbot.filters import JobFilter
from jobbot.http import make_session
from jobbot.models import Job
from jobbot.sources import SOURCES
from jobbot.store import SeenStore

log = logging.getLogger("jobbot")
ROOT = Path(__file__).resolve().parent.parent


def merge_duplicates(jobs: list[Job]) -> list[Job]:
    """Same title + company in several cities -> one row with extra locations."""
    by_key: dict[str, Job] = {}
    for job in jobs:
        keep = by_key.get(job.repost_key)
        if keep is None:
            by_key[job.repost_key] = job
        elif job.location and job.location != keep.location and job.location not in keep.extra_locations:
            keep.extra_locations.append(job.location)
    return list(by_key.values())


def sort_newest_first(jobs: list[Job]) -> list[Job]:
    return sorted(jobs, key=lambda j: (j.posted_minutes_ago is None, j.posted_minutes_ago or 0))


def run(config_path: Path, state_path: Path, dry_run: bool = False, since_minutes: int | None = None) -> int:
    cfg = load_config(config_path)
    if since_minutes:
        cfg["search"]["posted_within_minutes"] = since_minutes
    store = SeenStore(state_path)
    jfilter = JobFilter(cfg["filters"])
    repost_days = int(cfg["filters"]["repost_window_days"])
    session = make_session()
    stats: Counter[str] = Counter()

    matched: list[Job] = []
    for name, source_cfg in cfg["sources"].items():
        if not (source_cfg or {}).get("enabled"):
            continue
        cls = SOURCES.get(name)
        if cls is None:
            log.warning("unknown source '%s' in config, skipping", name)
            continue
        source = cls(source_cfg, cfg["search"], session)

        cards = source.search()
        stats[f"{name}_fetched"] += len(cards)

        # De-duplicate across keyword/location searches by uid. A job found by
        # both the India and the India-remote search keeps its "remote" tag.
        by_uid: dict[str, Job] = {}
        for c in cards:
            keep = by_uid.setdefault(c.uid, c)
            if c.work_type and not keep.work_type:
                keep.work_type = c.work_type
        unique = list(by_uid.values())

        for job in unique:
            if store.has_id(job.uid):
                stats["already_seen"] += 1
                continue

            ok, reason = jfilter.title_ok(job)
            if not ok:
                log.info("skip  %-45.45s | %s", job.title, reason)
                store.add_id(job.uid)
                stats["rejected"] += 1
                continue

            source.enrich(job)
            if source.needs_details() and not job.details_loaded:
                # Job page didn't load (e.g. 429). Don't judge it blind and
                # don't mark it seen: the next run will try again.
                log.info("later %-45.45s | job page didn't load, retry next run", job.title)
                stats["retry_later"] += 1
                continue

            ok, reason = jfilter.evaluate(job)
            if not ok:
                log.info("skip  %-45.45s | %s", job.title, reason)
                store.add_id(job.uid)
                stats["rejected"] += 1
                continue

            if store.recent_key(job.repost_key, repost_days):
                log.info("skip  %-45.45s | repost", job.title)
                store.add_id(job.uid)
                stats["reposts"] += 1
                continue

            log.info("MATCH %-45.45s | %s | %s", job.title, job.company, job.exp_label)
            matched.append(job)

    to_send = sort_newest_first(merge_duplicates(matched))
    stats["new_matches"] = len(to_send)
    log.info("summary: %s", dict(stats))

    if dry_run:
        print(notify.render_text(to_send) or "(no new matches)")
        return 0

    if to_send:
        if notify.email_configured():
            # If sending fails we exit before saving, so these jobs are retried next run.
            try:
                notify.send_email(to_send, cfg["notify"]["subject_prefix"], cfg["notify"]["timezone"])
            except smtplib.SMTPAuthenticationError:
                log.error(
                    "Email login rejected. SMTP_PASSWORD must be a 16-character Gmail App Password "
                    "(myaccount.google.com/apppasswords), not your normal Gmail password. Nothing saved."
                )
                return 1
        else:
            log.warning("SMTP_USER / SMTP_PASSWORD / EMAIL_TO not set, printing instead of emailing")
            print(notify.render_text(to_send))

    for job in matched:
        store.add_id(job.uid)
        store.add_key(job.repost_key)
    store.save()
    notify.write_github_summary(to_send, dict(stats))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch fresh jobs and email the new ones.")
    parser.add_argument("--config", default=str(ROOT / "config.yaml"))
    parser.add_argument("--state", default=str(ROOT / "data" / "seen_jobs.json"))
    parser.add_argument("--dry-run", action="store_true", help="print matches, don't email or save state")
    parser.add_argument("-q", "--quiet", action="store_true", help="only warnings and the summary")
    parser.add_argument(
        "--since-minutes", type=int, default=None,
        help="override posted_within_minutes for this run, e.g. 1440 to test on the last 24h",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    return run(Path(args.config), Path(args.state), dry_run=args.dry_run, since_minutes=args.since_minutes)


if __name__ == "__main__":
    sys.exit(main())
