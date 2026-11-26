"""Today's sport on TV, from tvkampen.com.

A sport day runs from 06:00 to 06:00 the next day, Oslo time. Any day from
DAYS_BACK before today to DAYS_AHEAD after can be asked for; each is fetched
once and kept until the next sport day starts.

Standard library only. Shared by server.py (local) and api/sport.py (Vercel).
"""

import json
import re
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    OSLO = ZoneInfo("Europe/Oslo")
except Exception:  # no tz database on the host
    OSLO = None

DAY_START_HOUR = 6
DAYS_BACK = 3
DAYS_AHEAD = 10
API_URL = "https://www.tvkampen.com/api/fixtures/bydate?day={day}&dayBreakHour={hour}&tz=Europe/Oslo"
FIXTURE_URL = "https://www.tvkampen.com/kamp/{slug}-{id}"
FETCH_TIMEOUT = 10
RETRY_SECONDS = 300
USER_AGENT = "Mozilla/5.0 (Nyheter sport)"

# Viaplay's linear channels are named "V sport …"
HIGHLIGHT_CHANNELS = re.compile(r"viaplay|^v sport|\btv ?2\b|\bnrk|\bhbo|\bvg\b", re.I)

# day (ISO) -> {"fixtures", "updated", "today"}; "today" is the sport day it was fetched on
_cache = {}
_failed = {}
_cache_lock = threading.Lock()


def _last_sunday(year, month):
    d = datetime(year, month + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def oslo_now():
    now = datetime.now(timezone.utc)
    if OSLO:
        return now.astimezone(OSLO)
    # CET/CEST by the EU rule: summer time from 01:00 UTC on the last Sunday
    # of March to 01:00 UTC on the last Sunday of October
    start = _last_sunday(now.year, 3).replace(hour=1, tzinfo=timezone.utc)
    end = _last_sunday(now.year, 10).replace(hour=1, tzinfo=timezone.utc)
    return now.astimezone(timezone(timedelta(hours=2 if start <= now < end else 1)))


def sport_day(now=None):
    """The date of the sport day `now` (Oslo time) falls in."""
    now = now or oslo_now()
    return (now - timedelta(hours=DAY_START_HOUR)).date()


def seconds_to_next_day(now=None):
    now = now or oslo_now()
    next_start = datetime.combine(sport_day(now) + timedelta(days=1), datetime.min.time(), now.tzinfo)
    next_start += timedelta(hours=DAY_START_HOUR)
    return max(60, int((next_start - now).total_seconds()))


def parse_start(text):
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
    except (AttributeError, ValueError):
        return 0


def to_fixture(raw):
    # is_streaming is false for linear TV channels (V sport, TV 2 Sport, Eurosport …)
    channels = [{"name": c["name"], "tv": c.get("is_streaming") is False}
                for c in raw.get("channels") or [] if c.get("name")]
    home, away = raw.get("home_team"), raw.get("visiting_team")
    score = None
    if raw.get("home_team_score") is not None and raw.get("visiting_team_score") is not None:
        score = f"{raw['home_team_score']}–{raw['visiting_team_score']}"
    return {
        "id": raw.get("fixture_id"),
        "title": f"{home} – {away}" if home and away else raw.get("title") or "",
        "start": parse_start(raw.get("date")),
        "sport": raw.get("sport") or "",
        "league": raw.get("league") or "",
        "info": raw.get("additional_info") or raw.get("extra_info") or "",
        "status": raw.get("status"),
        "score": score,
        "channels": channels,
        "highlight": any(HIGHLIGHT_CHANNELS.search(c["name"]) for c in channels),
        "url": FIXTURE_URL.format(slug=raw.get("fixture_slug"), id=raw.get("fixture_id")),
    }


def fetch_day(day):
    url = API_URL.format(day=day.isoformat(), hour=DAY_START_HOUR)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as res:
        days = json.load(res)

    fixtures = {}
    for entry in days:
        for group in ("oldFixtures", "newFixtures"):
            for raw in entry.get(group) or []:
                fixture = to_fixture(raw)
                fixtures.setdefault(fixture["id"], fixture)
    return sorted(fixtures.values(), key=lambda f: (f["start"], f["title"]))


def parse_day(text, today):
    """The requested day as a date, or None if it is missing, malformed or out of range."""
    try:
        day = date.fromisoformat(text) if text else today
    except ValueError:
        return None
    return day if -DAYS_BACK <= (day - today).days <= DAYS_AHEAD else None


def get_sport(day=None):
    """Return {"day", "today", "fixtures", "updated"} for `day` (a date, default today).

    Each day is fetched once per sport day; a failed fetch is retried after RETRY_SECONDS.
    """
    today = sport_day()
    day = day or today
    key = day.isoformat()
    with _cache_lock:
        cached = _cache.get(key)
        stale = not cached or cached["today"] != today.isoformat()
        if stale and time.time() - _failed.get(key, 0) >= RETRY_SECONDS:
            try:
                _cache[key] = {"fixtures": fetch_day(day), "updated": int(time.time()), "today": today.isoformat()}
                _failed.pop(key, None)
            except Exception as e:
                print(f"Failed to fetch sport for {day}: {e}")
                _failed[key] = time.time()
            # Forget days that have fallen out of range
            oldest = (today - timedelta(days=DAYS_BACK)).isoformat()
            for old in [k for k in _cache if k < oldest]:
                del _cache[old]
        cached = _cache.get(key)
        return {
            "day": key,
            "today": today.isoformat(),
            "daysBack": DAYS_BACK,
            "daysAhead": DAYS_AHEAD,
            "fixtures": cached["fixtures"] if cached else [],
            "updated": cached["updated"] if cached else 0,
        }
