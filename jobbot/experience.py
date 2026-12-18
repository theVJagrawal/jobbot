"""
Pull the required years of experience out of a job description.

Handles the usual Indian JD phrasings:
  "3-5 years", "3 to 5 yrs", "Experience: 2 - 4 Years", "4+ years",
  "minimum 3 years", "at least 2 years", "5 years of experience".

Degree-aware: many JDs (Goldman, JPMC, Microsoft, ...) give separate bars,
  "Bachelor's with 4+ years, or Master's with 2+ years, or PhD with 0".
Each number is tagged with the degree written closest to it in the same
clause. For someone with a Master's, the Master's bar is used when the JD
states one; PhD-only bars are ignored.

Otherwise, when a JD lists several numbers ("3-5 years overall, 2+ years in
Spring"), the line with the highest minimum is taken as the real requirement.
"""
from __future__ import annotations

import re
from typing import Optional

_NUM = r"(\d{1,2}(?:\.\d)?)"
_YRS = r"(?:years?|yrs?|yoe)\b"

_RANGE = re.compile(rf"{_NUM}\s*\+?\s*(?:-|–|—|to)\s*{_NUM}\s*\+?\s*{_YRS}", re.I)
_PREPLUS = re.compile(rf"\+\s*{_NUM}\s*{_YRS}", re.I)          # "+5 YOE", "(+5 years)"
_PLUS = re.compile(rf"{_NUM}\s*\+\s*{_YRS}", re.I)
_MIN = re.compile(rf"(?:minimum|min\.?|at\s*least|atleast)\s*(?:of\s*)?{_NUM}\s*\+?\s*{_YRS}", re.I)
_SINGLE = re.compile(rf"{_NUM}\s*{_YRS}", re.I)

# A number only counts if the text around it is about experience, so
# "a company with 4 offices" is less likely to trip it.
_CONTEXT = re.compile(
    r"exp|yoe|relevant|hands[\s-]*on|professional|working|industry|development|degree|master|bachelor|graduat",
    re.I,
)

# Degree words. "Master" alone is not enough ("Scrum Master", "Master Data"),
# it needs "Master's" / "Masters" / "Master degree|of|in".
_DEGREE = re.compile(
    r"(?P<phd>\bph\.?\s?d\b|\bdoctorate\b)"
    r"|(?P<master>\bmaster['’]s\b|\bmasters\b|\bmaster\s+(?:degree|of|in)\b|\bm\.?\s?tech\b"
    r"|\bm\.e\.?(?=[\s,/)])|\bm\.s\.?(?=[\s,/)])|\bmca\b|\bpost[\s-]?graduat\w*)"
    r"|(?P<bachelor>\bbachelor['’]?s?\b|\bb\.?\s?tech\b|\bb\.e\.?(?=[\s,/)])|\bb\.s\.?(?=[\s,/)])"
    r"|\bbca\b|\bundergrad\w*|\bgraduat\w*)",
    re.I,
)

# Clause breaks: newline, bullets, ';', or ". Next" (but not "B.E. Computer").
_BREAK = re.compile(r"[\n;•●▪]|(?<!\b[A-Za-z])\.\s+(?=[A-Z])")

# Ignore silly values ("25 years of excellence" about the company).
_MAX_SANE = 15

Req = tuple[float, Optional[float], Optional[str]]   # (min, max or None, degree tag)


def _degree_near(text: str, start: int, end: int) -> Optional[str]:
    """Degree written closest before the number in the same clause, else just after it."""
    back = text[max(0, start - 120): start]
    breaks = list(_BREAK.finditer(back))
    if breaks:
        back = back[breaks[-1].end():]
    found = list(_DEGREE.finditer(back))
    if found:
        return found[-1].lastgroup

    ahead = text[end: end + 60]
    b = _BREAK.search(ahead)
    if b:
        ahead = ahead[: b.start()]
    m = _DEGREE.search(ahead)
    return m.lastgroup if m else None


def find_requirements(text: str) -> list[Req]:
    """Every experience mention in the text, tagged with its degree (or None)."""
    if not text:
        return []
    taken: list[tuple[int, int]] = []   # spans already matched by a stronger pattern
    found: list[Req] = []

    def overlaps(span: tuple[int, int]) -> bool:
        return any(span[0] < e and s < span[1] for s, e in taken)

    def has_context(span: tuple[int, int]) -> bool:
        return bool(_CONTEXT.search(text[max(0, span[0] - 60): span[1] + 60]))

    for pattern, kind in ((_RANGE, "range"), (_MIN, "min"), (_PREPLUS, "plus"), (_PLUS, "plus"), (_SINGLE, "single")):
        for m in pattern.finditer(text):
            span = m.span()
            if overlaps(span) or not has_context(span):
                continue
            if kind == "range":
                lo, hi = float(m.group(1)), float(m.group(2))
                if lo > hi:
                    lo, hi = hi, lo
            else:
                lo, hi = float(m.group(1)), None
            if lo > _MAX_SANE:
                continue
            taken.append(span)
            found.append((lo, hi, _degree_near(text, *span)))
    return found


def requirement(text: str, degree: str = "bachelors") -> Optional[Req]:
    """
    The bar that applies to you.
      degree="masters":   use the Master's bar if the JD states one.
      degree="bachelors": ignore Master's/PhD-only bars when others exist.
    Returns (min, max or None, "master" if the Master's bar was used else None).
    """
    items = find_requirements(text)
    if not items:
        return None

    # PhD-only bars never apply (unless that's all there is).
    items = [r for r in items if r[2] != "phd"] or items

    if degree == "masters":
        masters = [r for r in items if r[2] == "master"]
        if masters:
            lo, hi, _ = min(masters, key=lambda r: r[0])
            return lo, hi, "master"
    else:
        items = [r for r in items if r[2] != "master"] or items

    lo, hi, _ = max(items, key=lambda r: r[0])
    return lo, hi, None


def parse_experience(text: str, degree: str = "bachelors") -> Optional[tuple[float, Optional[float]]]:
    """(min, max or None), or None if nothing found."""
    req = requirement(text, degree)
    return None if req is None else (req[0], req[1])


def label(req) -> str:
    if req is None:
        return "?"
    lo, hi = req[0], req[1]
    via = req[2] if len(req) > 2 else None
    fmt = lambda x: str(int(x)) if float(x).is_integer() else str(x)  # noqa: E731
    text = f"{fmt(lo)}-{fmt(hi)} yrs" if hi is not None else f"{fmt(lo)}+ yrs"
    return f"{text} (with Master's)" if via == "master" else text
