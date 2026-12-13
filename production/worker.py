import json
import logging
import os
import sys
from time import monotonic, sleep

from database import LOCK_ID, connect, list_sources, load_events, migrate, read_snapshot, save_snapshot
from ingestion import refresh
from model import MODEL, analyze


def migrate_snapshot():
    snapshot = json.load(sys.stdin)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        save_snapshot(db, snapshot, "legacy")
    print(f"Imported {len(snapshot['events'])} comparisons", flush=True)


def run():
    interval = max(60, int(os.environ.get("NEWS_REFRESH_SECONDS", "900")))
    while True:
        delay = interval
        try:
            with connect(autocommit=True) as db:
                if db.execute("SELECT pg_try_advisory_lock(%s) AS locked", (LOCK_ID,)).fetchone()["locked"]:
                    previous = read_snapshot(db)
                    rows = load_events(db, limit=200, recent=True)
                    for row in rows:
                        row["published"] = row["published"].isoformat()
                    previous["events"] = rows
                    db.execute("UPDATE ingestion_state SET started_at=now(),error=NULL WHERE id")
                    try:
                        feeds = [(row["name"], row["url"], row["kind"]) for row in list_sources(db)]
                        snapshot = refresh(previous, analyze, feeds)
                        with db.transaction():
                            save_snapshot(db, snapshot, MODEL)
                        print(f"RSS refresh: {snapshot['article_count']} articles, "
                              f"{len(snapshot['events'])} comparisons, {snapshot['pending_count']} queued", flush=True)
                        if snapshot["pending_count"]:
                            delay = min(interval, 90)
                    except Exception:
                        db.execute("UPDATE ingestion_state SET started_at=NULL,error=%s WHERE id",
                                   ("تعذّر تحديث تغطيات الأخبار.",))
                        raise
                else:
                    delay = 15
        except Exception:
            logging.exception("RSS refresh failed")
        deadline = monotonic() + delay
        while (remaining := deadline - monotonic()) > 0:
            sleep(min(15, remaining))
            try:
                with connect() as db:
                    if db.execute("SELECT 1 FROM feed_sources WHERE status='pending' LIMIT 1").fetchone():
                        break
            except Exception:
                logging.exception("Could not check for new sources")
                break


if __name__ == "__main__":
    if sys.argv[1:] == ["import"]:
        migrate()
        migrate_snapshot()
    else:
        migrate()
        run()
