from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from jobbot.models import Job

log = logging.getLogger(__name__)


def _posted(job: Job) -> str:
    return job.posted_text or job.posted_date or "?"


def _where(job: Job) -> str:
    extra = f" (+{len(job.extra_locations)} more)" if job.extra_locations else ""
    mode = f" [{job.work_type.capitalize()}]" if job.work_type else ""
    return f"{job.location}{extra}{mode}"


# --------------------------------------------------------------------------
# Renderers
# --------------------------------------------------------------------------

def render_text(jobs: list[Job]) -> str:
    lines = []
    for i, j in enumerate(jobs, 1):
        bits = [_posted(j), j.exp_label or "?"]
        if j.applicants:
            bits.append(j.applicants)
        lines.append(f"{i}. {j.title} | {j.company} | {_where(j)}")
        lines.append(f"   {' | '.join(bits)}")
        lines.append(f"   {j.url}")
    return "\n".join(lines)


def render_html(jobs: list[Job]) -> str:
    esc = html.escape
    rows = []
    for j in jobs:
        rows.append(
            "<tr>"
            f"<td><a href='{esc(j.url)}'><b>{esc(j.title)}</b></a></td>"
            f"<td>{esc(j.company)}</td>"
            f"<td>{esc(_where(j))}</td>"
            f"<td>{esc(_posted(j))}</td>"
            f"<td>{esc(j.exp_label or '?')}</td>"
            f"<td>{esc(j.applicants)}</td>"
            f"<td>{esc(j.source)}</td>"
            "</tr>"
        )
    head = "".join(
        f"<th align='left'>{h}</th>"
        for h in ("Role", "Company", "Location", "Posted", "Exp", "Applicants", "Source")
    )
    return (
        "<div style='font-family:Arial,sans-serif;font-size:14px'>"
        "<table cellpadding='6' cellspacing='0' border='1' style='border-collapse:collapse'>"
        f"<tr style='background:#f0f0f0'>{head}</tr>{''.join(rows)}</table>"
        "<p style='color:#777;font-size:12px'>Sent by jobbot. Newest first.</p></div>"
    )


def render_markdown(jobs: list[Job]) -> str:
    out = ["| Role | Company | Location | Posted | Exp | Applicants |", "|---|---|---|---|---|---|"]
    for j in jobs:
        title = j.title.replace("|", "/")
        out.append(
            f"| [{title}]({j.url}) | {j.company} | {_where(j)} | {_posted(j)} | "
            f"{j.exp_label or '?'} | {j.applicants} |"
        )
    return "\n".join(out)


# --------------------------------------------------------------------------
# Outputs
# --------------------------------------------------------------------------

def _now_in(tz: str) -> datetime:
    """Current time in tz; never crash over missing timezone data."""
    try:
        return datetime.now(ZoneInfo(tz))
    except Exception:
        log.warning("timezone '%s' not available, using IST (+05:30)", tz)
        return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def email_configured() -> bool:
    return all(os.getenv(k) for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"))


def send_email(jobs: list[Job], subject_prefix: str, tz: str) -> None:
    """Send via SMTP. Defaults to Gmail (needs an App Password, not your login password)."""
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "465"))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    to = [a.strip() for a in os.environ["EMAIL_TO"].split(",") if a.strip()]

    stamp = _now_in(tz).strftime("%d %b %H:%M")
    word = "job" if len(jobs) == 1 else "jobs"

    msg = EmailMessage()
    msg["Subject"] = f"{subject_prefix} {len(jobs)} new {word} ({stamp})"
    msg["From"] = user
    msg["To"] = ", ".join(to)
    msg.set_content(render_text(jobs))
    msg.add_alternative(render_html(jobs), subtype="html")

    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30) as s:
            s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(user, password)
            s.send_message(msg)
    log.info("emailed %d jobs to %s", len(jobs), ", ".join(to))


def write_github_summary(jobs: list[Job], stats: dict[str, int]) -> None:
    """Show the list on the GitHub Actions run page too (Actions tab)."""
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    parts = [f"### jobbot: {len(jobs)} new matches"]
    parts.append(" | ".join(f"{k}: {v}" for k, v in stats.items()))
    if jobs:
        parts.append(render_markdown(jobs))
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n\n".join(parts) + "\n")
