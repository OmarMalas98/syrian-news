from pathlib import Path
import os

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from ingestion import FEEDS

SCHEMA = Path(__file__).with_name("schema.sql")
LOCK_ID = 6139207
SCHEMA_LOCK_ID = 6139208


def connect(*, autocommit=False):
    return psycopg.connect(
        host=os.environ.get("PGHOST", "db"),
        dbname=os.environ.get("PGDATABASE", "news"),
        user=os.environ.get("PGUSER", "news"),
        password=os.environ["PGPASSWORD"],
        connect_timeout=5,
        row_factory=dict_row,
        autocommit=autocommit,
    )


def migrate():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_ID,))
        db.execute(SCHEMA.read_text(encoding="utf-8"))
        db.execute("""INSERT INTO feed_sources(publisher_id,url,status,item_count)
                      SELECT id,feed_url,coalesce(feed_status,'pending'),coalesce(feed_count,0)
                      FROM publishers WHERE feed_url IS NOT NULL ON CONFLICT (url) DO NOTHING""")
        for name, url, kind in FEEDS:
            db.execute("""INSERT INTO feed_sources(publisher_id,url,kind) VALUES (%s,%s,%s)
                          ON CONFLICT (url) DO UPDATE SET kind=EXCLUDED.kind
                          WHERE feed_sources.kind IS DISTINCT FROM EXCLUDED.kind""",
                       (publisher_id(db, name), url, kind))


def list_sources(db):
    return db.execute("""SELECT f.id,p.name,f.url,f.kind,f.status,f.item_count AS count,f.checked_at
                         FROM feed_sources f JOIN publishers p ON p.id=f.publisher_id
                         ORDER BY f.id""").fetchall()


def add_source(db, name, url):
    source = db.execute(
        """INSERT INTO feed_sources(publisher_id,url) VALUES (%s,%s)
           ON CONFLICT (url) DO NOTHING RETURNING id""",
        (publisher_id(db, name), url)
    ).fetchone()
    if source is None:
        raise ValueError("Duplicate feed")
    return source["id"]


def publisher_id(db, name):
    return db.execute(
        """INSERT INTO publishers (name) VALUES (%s)
           ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
           RETURNING id""", (name,)
    ).fetchone()["id"]


def save_article(db, article, ids):
    name = article["publisher"]
    if name not in ids:
        ids[name] = publisher_id(db, name)
    return db.execute(
        """INSERT INTO articles (publisher_id,url,title,published_at)
           VALUES (%s,%s,%s,%s)
           ON CONFLICT (url) DO UPDATE SET title=EXCLUDED.title,
               published_at=EXCLUDED.published_at,last_seen_at=now()
           RETURNING id""",
        (ids[name], article["url"], article["title"], article["published"]),
    ).fetchone()["id"]


def save_event(db, event, ids, model):
    latest = event["published"]
    members = []
    for article in event["articles"]:
        article_id = save_article(db, article, ids)
        result = article.get("analysis")
        if result:
            db.execute(
                """INSERT INTO analyses (article_id,text_source,model,result) VALUES (%s,%s,%s,%s)
                   ON CONFLICT (article_id) DO UPDATE SET
                     text_source=EXCLUDED.text_source,model=EXCLUDED.model,
                     result=EXCLUDED.result,analyzed_at=now()
                   WHERE (analyses.result ? 'error' AND NOT (EXCLUDED.result ? 'error'))
                      OR (EXCLUDED.model <> 'legacy' AND NOT (EXCLUDED.result ? 'error')
                          AND analyses.result IS DISTINCT FROM EXCLUDED.result)""",
                (article_id, article.get("text_source", "rss_summary"), model, Jsonb(result)),
            )
        members.append(article_id)

    # AICODE-NOTE: Reuse an event when its source list changes. An article
    # already attached to a separate event remains there to avoid chain merges.
    matches = db.execute(
        """SELECT event_id FROM event_articles WHERE article_id=ANY(%s)
           GROUP BY event_id ORDER BY count(*) DESC,event_id LIMIT 1""", (members,)
    ).fetchone()
    if matches:
        event_id = matches["event_id"]
    else:
        event_id = db.execute(
            "INSERT INTO events (title,published_at) VALUES (%s,%s) RETURNING id",
            (event["title"], latest)
        ).fetchone()["id"]
    for article_id in members:
        db.execute(
            "INSERT INTO event_articles VALUES (%s,%s) ON CONFLICT (article_id) DO NOTHING",
            (event_id, article_id)
        )
    db.execute(
        """UPDATE events SET title=%s,published_at=%s
           WHERE id=%s AND published_at<=%s""",
        (event["title"], latest, event_id, latest)
    )


def save_snapshot(db, snapshot, model):
    ids = {}
    for feed in snapshot.get("feeds", []):
        db.execute(
            """INSERT INTO feed_sources (publisher_id,url,status,item_count,checked_at)
               VALUES (%s,%s,%s,%s,%s)
               ON CONFLICT (url) DO UPDATE SET status=EXCLUDED.status,
                   item_count=EXCLUDED.item_count,checked_at=EXCLUDED.checked_at
               WHERE feed_sources.checked_at IS NULL OR feed_sources.checked_at<=EXCLUDED.checked_at""",
            (publisher_id(db, feed["name"]), feed["url"], feed["status"], feed["count"], snapshot.get("updated"))
        )
    for article in snapshot.get("discovered", []):
        save_article(db, article, ids)
    for event in snapshot["events"]:
        if len(event["articles"]) >= 2:
            save_event(db, event, ids, model)
    if snapshot.get("updated"):
        db.execute(
            """UPDATE ingestion_state SET updated_at=%s,started_at=NULL,error=NULL,
                 article_count=%s,pending_count=%s
               WHERE id AND (updated_at IS NULL OR updated_at<=%s)""",
            (snapshot["updated"], snapshot.get("article_count", 0),
             snapshot.get("pending_count", 0), snapshot["updated"])
        )


def load_events(db, *, limit=12, offset=0, query="", recent=False, event_id=None):
    conditions, params = [], []
    if recent:
        conditions.append("e.published_at>=now()-interval '7 days'")
    if event_id is not None:
        conditions.append("e.id=%s")
        params.append(event_id)
    if query:
        conditions.append("""(strpos(lower(e.title),lower(%s))>0 OR EXISTS (
             SELECT 1 FROM event_articles links JOIN articles a ON a.id=links.article_id
             JOIN publishers p ON p.id=a.publisher_id WHERE links.event_id=e.id
             AND (strpos(lower(a.title),lower(%s))>0 OR strpos(lower(p.name),lower(%s))>0)
           ))""")
        params.extend([query] * 3)
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    return db.execute(
        f"""WITH selected AS (
                SELECT e.id,e.title,e.published_at FROM events e {where}
                ORDER BY e.published_at DESC,e.id DESC LIMIT %s OFFSET %s
            )
            SELECT s.id,s.title,s.published_at AS published,
                   jsonb_agg(jsonb_build_object(
                     'url',a.url,'publisher',p.name,'title',a.title,'published',a.published_at,
                     'text_source',x.text_source,'analysis',coalesce(x.result,'{{}}'::jsonb)
                   ) ORDER BY a.published_at,a.id) AS articles
            FROM selected s JOIN event_articles ea ON ea.event_id=s.id
            JOIN articles a ON a.id=ea.article_id JOIN publishers p ON p.id=a.publisher_id
            LEFT JOIN analyses x ON x.article_id=a.id
            GROUP BY s.id,s.title,s.published_at ORDER BY s.published_at DESC,s.id DESC""",
        (*params, limit, offset)
    ).fetchall()


def read_snapshot(db):
    row = db.execute(
        """SELECT updated_at AS updated, article_count, pending_count, error,
           coalesce(started_at > now()-interval '20 minutes',false) AS running
           FROM ingestion_state WHERE id"""
    ).fetchone()
    row["feeds"] = [{key: source[key] for key in ("name","url","status","count")} for source in list_sources(db)]
    return row
