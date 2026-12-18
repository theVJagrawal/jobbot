from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_config(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}

    # Fill defaults so the rest of the code can index without guards.
    cfg.setdefault("search", {})
    cfg["search"].setdefault("keywords", [])
    cfg["search"].setdefault("locations", ["India"])
    cfg["search"].setdefault("posted_within_minutes", 90)

    cfg.setdefault("filters", {})
    f = cfg["filters"]
    f.setdefault("experience", {})
    f["experience"].setdefault("min_years", 0)
    f["experience"].setdefault("max_years", 99)
    f["experience"].setdefault("keep_if_unknown", True)
    f["experience"].setdefault("degree", "bachelors")
    f.setdefault("title_must_match_any", [])
    f.setdefault("title_exclude", [])
    f.setdefault("max_applicants", None)
    f.setdefault("must_mention_any", [])
    f.setdefault("seniority_exclude", [])
    f.setdefault("repost_window_days", 3)

    cfg.setdefault("sources", {})
    cfg.setdefault("notify", {})
    cfg["notify"].setdefault("timezone", "Asia/Kolkata")
    cfg["notify"].setdefault("subject_prefix", "[jobbot]")

    # Locations may be plain strings or {name, geo_id}; normalise to dicts.
    cfg["search"]["locations"] = [
        loc if isinstance(loc, dict) else {"name": str(loc)}
        for loc in cfg["search"]["locations"]
    ]
    return cfg
