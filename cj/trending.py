"""Automated topic discovery: pick the next real, currently-trending movie/show from TMDB's own
trending endpoint (what a global audience is actually searching for THIS week), skip anything we
already made, skip titles with too few raters (MIN_VOTE_COUNT) and queue it into topics.csv."""
import csv
from datetime import date

from . import config, tmdb


def _existing_ids():
    try:
        rows = list(csv.DictReader(open(config.TOPICS_CSV, encoding="utf-8")))
    except FileNotFoundError:
        rows = []
    return rows, {r.get("tmdb_id") for r in rows if r.get("tmdb_id")}


def run():
    rows, have = _existing_ids()
    added = []
    for window in ("week", "day"):
        for item in tmdb.trending("all", window):
            media_type = item.get("media_type")
            if media_type not in ("movie", "tv"):
                continue
            tid = str(item["id"])
            if tid in have or item.get("vote_count", 0) < config.MIN_VOTE_COUNT:
                continue
            title = item.get("title") or item.get("name")
            if not title:
                continue
            have.add(tid)
            rows.append({
                "id": f"t{date.today():%m%d}-{tid}",
                "title": title,
                "tmdb_id": tid,
                "media_type": media_type,
                "status": "pending",
                "date": "",
                "youtube_url": "",
            })
            added.append(f"{title} ({media_type}, TMDB {tid})")
            if len(added) >= config.TRENDING_TAKE:
                break
        if len(added) >= config.TRENDING_TAKE:
            break
    if not rows:
        raise SystemExit("TMDB returned nothing usable; check TMDB_API_KEY.")
    fields = ["id", "title", "tmdb_id", "media_type", "status", "date", "youtube_url"]
    with open(config.TOPICS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    report = config.ROOT / "research" / f"trending-{date.today()}.md"
    report.parent.mkdir(exist_ok=True)
    report.write_text(f"# Trending pull {date.today()}\n\nAdded to topics.csv:\n\n" +
                      "\n".join(f"- {a}" for a in added) + ("\n" if added else "(nothing new this week)\n"))
    print("trending: added", added or "(nothing new)")
