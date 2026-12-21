"""Private Greenhouse discovery, evidence review and application log."""
import argparse
from datetime import date, datetime
from html import escape, unescape
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen

from relay import norm, evidence_url

STAGES = ("saved", "applied", "interview", "offer", "rejected", "withdrawn", "accepted")


def has(text, term):
    return bool(norm(term)) and f" {norm(term)} " in f" {norm(text)} "


def fetch(board):
    if not re.fullmatch("[a-zA-Z0-9_-]+", board):
        raise ValueError("invalid board")
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    with urlopen(url, timeout=25) as response:
        return json.load(response)["jobs"]


def discover(config, read=fetch):
    jobs, failed = {}, []
    for board in config["boards"]:
        try:
            rows = read(board)
            if not isinstance(rows, list):
                raise ValueError("invalid feed")
            board_jobs = {}
            seen_ids = set()
            for row in rows:
                if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0 or row["id"] in seen_ids:
                    raise ValueError("malformed or duplicate job ID")
                seen_ids.add(row["id"])
                title, place = row["title"], row["location"]["name"]
                if any(has(title, t) for t in config.get("exclude_titles", [])):
                    continue
                if not any(has(title, t) for t in config["titles"]):
                    continue
                if not any(has(place, t) for t in config["locations"]):
                    continue
                link = row["absolute_url"]
                if not evidence_url(link) or not isinstance(row["id"], int):
                    raise ValueError("invalid job")
                body = re.sub("<[^>]*>", " ", unescape(row.get("content") or ""))
                board_jobs[f"{board}-{row['id']}"] = (title, place, link, " ".join(body.split()))
            # Commit a board snapshot only after every row has been processed.
            jobs.update(board_jobs)
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
            failed.append(f"{board} ({type(exc).__name__})")
    return jobs, failed


def match(body, skills, lines):
    required = [term for term in skills if has(body, term)]
    hits = [term for term in required if any(has(line, term) for line in lines)]
    ranked = sorted(lines, key=lambda line: sum(has(line, t) for t in hits), reverse=True)
    return hits, [t for t in required if t not in hits], [
        line for line in ranked if any(has(line, t) for t in hits)][:2]


def log(db, key, stage, due="", note=""):
    if due:
        date.fromisoformat(due)
    if stage not in STAGES or not db.execute("SELECT 1 FROM jobs WHERE id=?", (key,)).fetchone():
        raise ValueError("Unknown stage or vacancy")
    db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
               (key, datetime.now().isoformat(timespec="minutes"), stage, due, note))


def connect(folder):
    db = sqlite3.connect(folder / "tracker.sqlite")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,title,place,url,body,seen,current);
        CREATE TABLE IF NOT EXISTS events(id,stamp,stage,due,note);
    """)
    return db


def refresh(db, jobs):
    db.execute("UPDATE jobs SET current=0")
    for key, fields in jobs.items():
        db.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?,1)",
                   (key, *fields, date.today().isoformat()))


def render(db, skills, lines, failed):
    cards = []
    unavailable = {entry.split(" (", 1)[0] for entry in failed}
    from collections import Counter
    counts = Counter((k.rsplit("-", 1)[0], norm(t), norm(p))
                     for k, t, p in db.execute("SELECT id,title,place FROM jobs WHERE current=1"))
    for key, title, place, url, body, seen, current in db.execute("SELECT * FROM jobs"):
        events = db.execute("SELECT stamp,stage,due,note FROM events WHERE id=? ORDER BY rowid DESC",
                            (key,)).fetchall()
        board = key.rsplit("-", 1)[0]
        if not current and not events and board not in unavailable:
            continue
        hits, gaps, evidence = match(body, skills, lines)
        history = "".join(f"<li>{escape(' · '.join(filter(None, event)))}</li>" for event in events)
        due = events[0][2] if events else ""
        state = ("Listed in feed" if current else
                 "Feed unavailable · last listed" if board in unavailable else "Unconfirmed · last listed")
        if current and counts[key.rsplit("-", 1)[0], norm(title), norm(place)] > 1:
            state = "Possible duplicate · " + state
        draft = (f"I am interested in the {title} position in {place}. " + " ".join(evidence)
                 if evidence else "Add relevant evidence before drafting.")
        card = f"""<article><small>{escape(key)} · {state} {seen}</small>
<h2><a rel="noreferrer" href="{escape(url)}">{escape(title)}</a></h2>{escape(place)}
<p><b>Shared terms</b> {escape(', '.join(hits) or 'None')}</p>
<p><b>Check evidence</b> {escape(', '.join(gaps) or 'No additional configured terms')}</p>
<ol>{history}</ol><details><summary>Draft opening and listing</summary>
<p>{escape(draft)}</p><hr>{escape(body)}</details></article>"""
        cards.append((not bool(due), due, not current, -len(hits), card))
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Private search</title>
<style>body{max-width:48rem;margin:auto;padding:2rem;background:#edf4f2;color:#163731;font:17px/1.5 system-ui}
article{background:white;padding:1.4rem;margin:1rem 0;border-left:5px solid teal}
h2{margin:.4rem 0}a,summary{color:#006460;cursor:pointer}small{overflow-wrap:anywhere}</style>
<main><h1>Private job search</h1>Follow-ups first, then current listings by shared terms.
Check every claim and link before applying. Dates reflect the last scan.""" + (
        f"<p>Unavailable feeds · {escape(', '.join(failed) or 'None')}</p>"
        + "".join(c[-1] for c in sorted(cards)) + "</main></html>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--record", nargs=2, metavar=("ID", "STAGE"))
    parser.add_argument("--due", default="")
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    folder = args.folder.resolve()
    if folder.is_relative_to(Path(__file__).resolve().parent):
        parser.error("Keep private data outside the source directory")
    config = json.loads((folder / "config.json").read_text(encoding="utf-8-sig"))
    lines = (folder / "evidence.txt").read_text(encoding="utf-8-sig").splitlines()
    with connect(folder) as db:
        status = folder / "failed.json"
        if args.scan:
            jobs, failed = discover(config)
            refresh(db, jobs)
            status.write_text(json.dumps(failed), encoding="utf-8")
            print(len(jobs), "matches. Unavailable:", failed)
        if args.record:
            log(db, *args.record, args.due, args.note)
        failed = json.loads(status.read_text(encoding="utf-8")) if status.exists() else []
        page = render(db, config["skills"], lines, failed)
        (folder / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()

