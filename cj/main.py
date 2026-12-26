"""Run: python -m cj.main [--topic "TRENDING"|""] [--no-upload]
With no --topic (or blank), picks the next pending title from topics.csv, makes the video, uploads it
PRIVATE (scheduled to go public later so you can review first), writes a review file.
--topic TRENDING pulls fresh trending movies/shows from TMDB into topics.csv (no video made this run)."""
import argparse
import csv
import json
import os
import re
import subprocess
import time
from datetime import date, datetime, timedelta

from . import assemble, config, script as scriptmod, tmdb, upload, voice


def next_row():
    """Newest pending title that is STILL trending on TMDB and still new; older ones are marked stale."""
    from . import trending
    rows = trending.read_rows()
    done_tmdb_ids = {r["tmdb_id"] for r in rows if r["status"].strip().lower() not in ("pending", "", "stale")}
    try:
        now = trending.trending_now()
    except Exception as e:
        print("  could not re-check TMDB trending:", e)
        now = None
    pick, changed = None, False
    for r in sorted(rows, key=lambda r: r.get("added", ""), reverse=True):
        if r["status"].strip().lower() != "pending":
            continue
        if r["tmdb_id"] in done_tmdb_ids:
            print(f"  skipping '{r['title']}' - already made under another row")
            continue
        if now is not None and r["tmdb_id"] not in now:
            print(f"  stale: '{r['title']}' is no longer trending")
            r["status"], changed = "stale", True
            continue
        try:
            ok, why = trending.fresh(r["media_type"], tmdb.details(r["media_type"], r["tmdb_id"]))
        except Exception:
            ok, why = True, ""
        if not ok:
            print(f"  stale: '{r['title']}' ({why})")
            r["status"], changed = "stale", True
            continue
        pick = r
        break
    if changed:
        trending.write_rows(rows)
    if pick:
        return pick
    raise SystemExit("No pending title is still trending. Run with --topic TRENDING to pull fresh ones.")


def mark_row(row_id, status, url=""):
    rows = list(csv.DictReader(open(config.TOPICS_CSV, encoding="utf-8")))
    fields = list(rows[0].keys())
    for r in rows:
        if r["id"] == row_id:
            r.update(status=status, date=str(date.today()), youtube_url=url)
    with open(config.TOPICS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def _persist_status():
    """Commit+push topics.csv RIGHT NOW, the instant a title is marked done - not at the end of the job.
    This used to happen only in the workflow's very last step, so any crash, timeout, or git-push race in
    between left topics.csv saying "pending" even though the video was already uploaded; the next run (or
    a day later) would then pick the same row again and upload the SAME title a second time. Pushing here,
    immediately after upload, closes that window almost completely."""
    root = str(config.ROOT)

    def run(*cmd):
        return subprocess.run(["git", *cmd], cwd=root, capture_output=True, text=True)

    run("config", "user.name", "cj-bot")
    run("config", "user.email", "cj-bot@users.noreply.github.com")
    run("add", "topics.csv")
    c = run("commit", "-m", "topics.csv: mark published (immediate, to prevent re-upload)")
    if c.returncode != 0 and "nothing to commit" not in (c.stdout + c.stderr).lower():
        print("  status commit warning:", (c.stdout + c.stderr).strip()[:300])
    for attempt in range(5):
        p = run("pull", "--rebase", "-q")
        if p.returncode != 0:
            run("rebase", "--abort")
            time.sleep(5 * (attempt + 1))
            continue
        push = run("push")
        if push.returncode == 0:
            return
        time.sleep(5 * (attempt + 1))
    print("  WARNING: could not push the 'already uploaded' status for this title - "
          "if a run crashes before the final save step, it may get re-uploaded. Check topics.csv manually.")


def release_time():
    """Next 6:00 PM US Eastern that is at least 14 hours away (time for the owner to review)."""
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/New_York"))
    taken_file = config.ROOT / "research" / "release_dates.txt"
    taken = set(taken_file.read_text().split()) if taken_file.exists() else set()
    t = now.replace(hour=18, minute=0, second=0, microsecond=0)
    while t - now < timedelta(hours=14) or t.strftime("%Y-%m-%d") in taken:
        t += timedelta(days=1)
    taken_file.parent.mkdir(exist_ok=True)
    with open(taken_file, "a") as f:
        f.write(t.strftime("%Y-%m-%d") + "\n")
    return t


def fmt(t):
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def _verdict(rating):
    """A verdict label straight from TMDB's own numeric rating - never an invented opinion. Used only
    to drive the closing "stamp" visual beat (Halftone Dossier style, see visuals.py)."""
    try:
        r = float(rating)
    except (TypeError, ValueError):
        return None
    if r <= 0:
        return None
    if r >= 7.5:
        return "MUST WATCH"
    if r >= 6.0:
        return "WORTH IT"
    if r >= 4.5:
        return "MIXED BAG"
    return "YOUR CALL"


def description(s, title_url=""):
    lines = [s["description"].strip(), "", "Chapters:"]
    for i, sec in enumerate(s["sections"]):
        lines.append(f"{fmt(0 if i == 0 else sec['start'])} {sec['heading'] if i else 'Intro'}")
    lines += ["", f"{s.get('comment_question', '')}", "", "Source: TMDB (The Movie Database)."]
    if title_url:
        lines.append(f"More info: {title_url}")
    lines += ["", "Images used are official poster/backdrop/cast stills; no footage from the film or show is used.",
              "", "#movies #tvshows #entertainment"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    if a.topic.strip().upper().startswith("TRENDING"):
        from . import trending
        trending.run()
        raise SystemExit(0)
    if a.topic.strip().upper().startswith("SAMPLES"):
        from . import samples
        samples.run()
        raise SystemExit(0)
    if a.topic.strip().upper().startswith("DIAGNOSE"):
        scriptmod.diagnose()
        raise SystemExit(0)

    subprocess.run(["git", "pull", "--rebase", "-q"], cwd=str(config.ROOT), capture_output=True)  # freshest topics.csv
    row = next_row()
    title, tmdb_id, media_type = row["title"], row["tmdb_id"], row["media_type"]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    today = str(date.today())
    work = config.WORK / slug
    work.mkdir(parents=True, exist_ok=True)
    outdir = config.OUTPUT / f"{today}-{slug}"
    outdir.mkdir(parents=True, exist_ok=True)

    print("Fetching TMDB details:", title)
    d = tmdb.details(media_type, tmdb_id)
    cert = tmdb.certification(media_type, d)
    posters, backdrops = tmdb.images(media_type, tmdb_id)
    cast_photos = tmdb.cast_images(d)
    if not posters and not backdrops and not cast_photos:
        raise SystemExit(f"TMDB has no poster/backdrop/cast images for {title} ({tmdb_id}); skipping.")
    release_date = d.get("release_date") or d.get("first_air_date") or "unknown"
    facts = scriptmod._facts_brief(d, cert)

    sp = config.ROOT / "cache" / f"{slug}.json"
    sp.parent.mkdir(exist_ok=True)
    if sp.exists():
        s = json.loads(sp.read_text())
        scriptmod._sanitize(s)  # strip any legacy "stock" beats from an older cached script
    else:
        s = scriptmod.make_script(title, media_type, release_date, facts)
        sp.write_text(json.dumps(s, indent=2))
    verdict = _verdict(d.get("vote_average"))
    if verdict and s["sections"]:
        last_visuals = s["sections"][-1]["visuals"]
        if not any(v.get("type") == "stamp" for v in last_visuals):
            rating = d.get("vote_average")
            last_visuals.append({"type": "stamp", "text": verdict,
                                  "sub": f"{rating:.1f}/10 TMDB" if rating else "TMDB"})
    (work / "script.json").write_text(json.dumps(s, indent=2))

    narration, words, total = voice.narrate(s, work)
    video = work / "video.mp4"
    video, thumb = assemble.build(s, work, narration, words, video, posters, backdrops, cast_photos)
    title_url = f"https://www.themoviedb.org/{media_type}/{tmdb_id}"
    desc = description(s, title_url)

    short_files = []
    try:
        from . import shorts
        for i, sh in enumerate(shorts.pick(s, words)):
            f, t = shorts.render(sh, video, work, i)
            short_files.append((sh, f, t))
    except Exception as e:
        print("  shorts skipped:", e)

    post_id, url, release = None, None, None
    short_urls = []
    if not a.no_upload and os.environ.get("UPLOAD", "true").lower() == "true":
        release = release_time()
        post_id, url = upload.upload(str(video), str(thumb), s["title"], desc, s.get("tags", []),
                                     scheduled_for=release.isoformat(timespec="minutes"))
        # Mark + push THIS INSTANT, before anything else - the main video is now live on YouTube and must
        # never be re-uploaded, even if a short's upload or a later step crashes the rest of this run.
        mark_row(row["id"], "scheduled", url or str(post_id))
        _persist_status()
        for i, (sh, f, t) in enumerate(short_files):
            when = (release + timedelta(days=1 + i)).replace(hour=16)
            sdesc = f"{sh['title']}\n\nFull breakdown on the channel: {s['title']}\n#shorts #movies #tvshows"
            try:
                spid, surl = upload.upload(str(f), str(t), sh["title"][:95] + " #shorts", sdesc,
                                           s.get("tags", [])[:8], scheduled_for=when.isoformat(timespec="minutes"))
                short_urls.append((sh["title"], when, surl or spid))
            except Exception as e:
                print("  short upload failed:", e)
    else:
        mark_row(row["id"], "rendered", "")
        _persist_status()
    for i, (sh, f, t) in enumerate(short_files):
        (outdir / f"short{i}.jpg").write_bytes(t.read_bytes())

    (outdir / "script.json").write_text(json.dumps({k: v for k, v in s.items() if k != "research"}, indent=2))
    (outdir / "facts.md").write_text(facts)
    (outdir / "thumbnail.jpg").write_bytes(thumb.read_bytes())
    review = [f"# {s['title']}", "", f"- Title/show: {title} ({media_type}, TMDB {tmdb_id})",
              f"- Length: {fmt(total)}",
              f"- Goes PUBLIC automatically at: {release:%a %d %b %Y, %I:%M %p} US Eastern" if release else "- Not uploaded",
              f"- YouTube: {url or 'appears in Studio as Scheduled'}", f"- Zernio post: {post_id}",
              "", "## Shorts", *[f"- {t} -> public {w:%a %d %b %I:%M %p} ET ({u})" for t, w, u in short_urls],
              "", "## Before it goes live",
              "- Watch the hook (first 30s) and make sure nothing past the first act got spoiled.",
              "- Don't like it? Delete it in YouTube Studio before the release time.",
              "", "## Title (best of 10, linted)", s["title"], "",
              *[f"- {c['score']}: {c['title']}" for c in s.get("title_candidates", [])],
              "", "## Target searches", *[f"- {q}" for q in s.get("search_queries", [])],
              "", "## Description", "```", desc, "```", "", "## TMDB facts used (only source of plot/cast info)",
              "```", facts, "```", "", "## Script"]
    for sec in s["sections"]:
        review += [f"### [{fmt(sec['start'])}] {sec['heading']}", sec["narration"], ""]
    (outdir / "REVIEW.md").write_text("\n".join(review))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"## {s['title']}\n\nLength {fmt(total)}. Release: {release} ET. {url}\n\n"
                    f"Review file: output/{outdir.name}/REVIEW.md\n")
    print("DONE", s["title"], url)


if __name__ == "__main__":
    main()
