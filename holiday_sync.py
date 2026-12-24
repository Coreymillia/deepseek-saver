#!/usr/bin/env python3
"""Fetch Chinese public holiday dates for the DeepSeek off-peak indicator.

Uses the community-maintained holiday-cn dataset, which tracks the official
Chinese government holiday announcements:
    https://github.com/NateScarlet/holiday-cn
"""

from __future__ import annotations

import json
import urllib.request

FEED_URL = "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/{year}.json"
USER_AGENT = "SystemScreensavers/1.0"


def fetch_year(year: int, timeout: float = 8.0) -> list[str]:
    """Return ISO dates of days off for a given year."""
    url = FEED_URL.format(year=year)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dates = []
    for day in data.get("days", []):
        if day.get("isOffDay") and isinstance(day.get("date"), str):
            dates.append(day["date"])
    return dates


def fetch_china_holidays(years: list[int], timeout: float = 8.0) -> tuple[list[str], list[str]]:
    """Fetch several years. Returns (sorted unique ISO dates, error messages)."""
    found: set[str] = set()
    errors: list[str] = []
    for year in years:
        try:
            found.update(fetch_year(year, timeout=timeout))
        except Exception as exc:
            errors.append(f"{year}: {exc}")
    return sorted(found), errors
