"""Automated topic discovery: only movies/shows people are watching and searching for RIGHT NOW.
TMDB trending (day + week), ranked by popularity, and only if it is new: a movie released in the last ~4 months
(or out within 6 weeks), a series with an episode in the last ~3 months (or one coming within a month).
Old classics that trend for a holiday or an anniversary are skipped. Newest pulls go to the top of topics.csv."""
import csv
from datetime import date, timedelta

from . import config, tmdb

FIELDS = ["id", "title", "tmdb_id", "media_type", "status", "date", "youtube_url", "added", "why"]
STALE_DAYS = 7


def _d(s):
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def fresh(media_type, d, today=None):
    """(True, reason) if this title is new enough to be a trend worth covering now."""
    today = today or date.today()
    if media_type == "movie":
        rel = _d(d.get("release_date"))
        if rel and today - timedelta(days=120) <= rel <= today + timedelta(days=45):
            return True, f"movie released {rel}"
        return False, f"movie release date {rel} is not recent"
    last, nxt, first = _d(d.get("last_air_date")), _d((d.get("next_episode_to_air") or {}).get("air_date")), \
        _d(d.get("first_air_date"))
    if nxt and nxt <= today + timedelta(days=30):
        return True, f"new episode on {nxt}"
    if last and last >= today - timedelta(days=90):
        return True, f"episode aired {last}" + (" (new series)" if first and first >= today - timedelta(days=365) else "")
    return False, f"last episode {last} is not recent"


def read_rows():
    try:
        rows = list(csv.DictReader(open(config.TOPICS_CSV, encoding="utf-8")))
    except FileNotFoundError:
        rows = []
    for r in rows:
        for f in FIELDS:
            r.setdefault(f, "")
        if not r["added"] and r["id"][:1] == "t" and r["id"][1:5].isdigit():
            r["added"] = f"{date.today().year}-{r['id'][1:3]}-{r['id'][3:5]}"
    return rows


def write_rows(rows):
    with open(config.TOPICS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def trending_now():
    """{tmdb_id: item} for everything TMDB lists as trending today or this week."""
    out = {}
    for window in ("day", "week"):
        for item in tmdb.trending("all", window):
            if item.get("media_type") in ("movie", "tv"):
                out.setdefault(str(item["id"]), item)
    return out


def run():
    rows = read_rows()
    have = {r["tmdb_id"] for r in rows}
    today = date.today()
    for r in rows:  # this channel only covers what is trending now
        if r["status"] == "pending" and r["added"] and r["added"] < str(today - timedelta(days=STALE_DAYS)):
            r["status"] = "stale"
    now = trending_now()
    cands = sorted(now.values(), key=lambda i: -(i.get("popularity") or 0))
    added, skipped = [], []
    for item in cands:
        tid, media_type = str(item["id"]), item["media_type"]
        title = item.get("title") or item.get("name")
        if not title or tid in have or item.get("vote_count", 0) < config.MIN_VOTE_COUNT:
            continue
        try:
            ok, why = fresh(media_type, tmdb.details(media_type, tid))
        except Exception as e:
            ok, why = False, f"details failed: {e}"
        if not ok:
            skipped.append(f"{title}: {why}")
            continue
        have.add(tid)
        added.append({"id": f"t{today:%m%d}-{tid}", "title": title, "tmdb_id": tid, "media_type": media_type,
                      "status": "pending", "date": "", "youtube_url": "", "added": str(today), "why": why})
        if len(added) >= config.TRENDING_TAKE:
            break
    write_rows(added + rows)
    report = config.ROOT / "research" / f"trending-{today}.md"
    report.parent.mkdir(exist_ok=True)
    report.write_text(f"# Trending pull {today}\n\nAdded (newest first):\n\n" +
                      "\n".join(f"- {a['title']} ({a['media_type']}, TMDB {a['tmdb_id']}): {a['why']}" for a in added) +
                      "\n\nSkipped as not new:\n\n" + "\n".join(f"- {x}" for x in skipped[:30]) + "\n")
    print("trending: added", [a["title"] for a in added] or "(nothing new)", "| skipped old:", len(skipped))
    return added
