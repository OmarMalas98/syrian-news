from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import logging
import math
import re
import unicodedata

from bs4 import BeautifulSoup
from publisher_http import canonical_url, download

FEEDS = (
    ("سانا", "https://sana.sy/feed/", "repair"),
    ("عنب بلدي", "https://www.enabbaladi.net/feed/", ""),
    ("تلفزيون سوريا", "https://www.syria.tv/rss", ""),
    ("الوطن", "https://alwatan.sy/feed/", ""),
    ("زمان الوصل", "https://www.zamanalwsl.net/news/rss/15", ""),
    ("حلب اليوم", "https://halabtodaytv.net/feed", ""),
    ("سوريا على طول", "https://syriadirect.org/ar/feed/", ""),
    ("الشبكة السورية لحقوق الإنسان", "https://snhr.org/arabic/feed/", ""),
    ("الجزيرة", "https://www.aljazeera.net/aljazeerarss/ar.xml", "syria"),
)
WINDOW = timedelta(days=7)
STOP = set("في من الى على عن ان مع بعد قبل خلال لدى بين كان كانت هذا هذه ذلك التي الذي حتى وقد وهو وهي كما قال قالت سوريا سوري السوري السورية اخبار اليوم جديد عاجل تقرير".split())
SYRIA = re.compile(r"سوري[اةهوي]|السوري|دمشق|حلب|السويداء|دير الزور|حمص|اللاذقي[ةه]|الحسك[ةه]|القنيطر[ةه]|درعا|ادلب|حماة|طرطوس|الرقة|عفرين|منبج|عزاز|تدمر|بانياس|القامشلي|سراقب|دوما|جرمانا|الغوط[ةه]|قسد")
DAILY = re.compile(r"(?:خلال|في) (?:ال[ -]*)?(?:24|٢٤|اربع وعشرين)|حصيلة يومية")
DAMASCUS = timezone(timedelta(hours=3))
CONTENT = ("[itemprop=articleBody], .entry-content, .post-content, .td-post-content, "
           ".article-body, .article-content, .body-article, .article-p-wrapper, .wysiwyg, main article, article")
CONTROL = re.compile(r"<[/]?(?:\|ifm\||ifm\|)", re.IGNORECASE)


def normalize(value):
    return "".join(c for c in value.translate(str.maketrans("أإآى", "اااي"))
                   if unicodedata.category(c) not in {"Mn", "Cf"} and c != "ـ")


def as_text(html):
    return " ".join(BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True).split())


def fetch_feed(feed, now):
    publisher, url, kind = feed
    host = urlsplit(url).hostname.removeprefix("www.")
    body = download(url, host)
    if kind == "repair":
        # AICODE-NOTE: SANA repeats the same media declaration on its RSS root.
        declaration = b'xmlns:media="http://search.yahoo.com/mrss/"'
        body = re.sub(re.escape(declaration) + rb"\s+" + re.escape(declaration), declaration, body, count=1)
    root = ET.fromstring(body)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Expected an RSS feed")
    rows = []
    for item in root.findall("./channel/item")[:45]:
        try:
            link = canonical_url(item.findtext("link", ""))
            if urlsplit(link).hostname.removeprefix("www.") != host:
                continue
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
            published = published.replace(tzinfo=published.tzinfo or timezone.utc).astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            continue
        if not now - WINDOW <= published <= now + timedelta(hours=6):
            continue
        title = as_text(item.findtext("title"))
        description = as_text(item.findtext("description"))
        content = as_text(item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded"))
        if not title or not SYRIA.search(normalize(title + " " + description[:500])):
            continue
        rows.append({"publisher": publisher, "title": title, "url": link, "published": published.isoformat(),
                     "summary": description[:2500], "rss_text": content[:5500]})
    return rows


def safe_feed(feed, now):
    try:
        rows = fetch_feed(feed, now)
        return {"name": feed[0], "url": feed[1], "count": len(rows), "status": "ok"}, rows
    except (ValueError, ET.ParseError, OSError) as exc:
        logging.warning("Feed %s: %s", feed[0], type(exc).__name__)
        return {"name": feed[0], "url": feed[1], "count": 0, "status": "error"}, []


def tokenize(text):
    words = re.findall(r"[\u0621-\u064a]{3,}|\d{2,}", normalize(text))
    return {word for word in words if word not in STOP}


def pair_score(left, right, title_words, body_words, weights):
    a, b = left["url"], right["url"]
    if left["publisher"] == right["publisher"]:
        return 0
    left_time = datetime.fromisoformat(left["published"])
    right_time = datetime.fromisoformat(right["published"])
    delta = abs(left_time - right_time)
    if delta > timedelta(hours=54):
        return 0
    if DAILY.search(normalize(left["title"])) or DAILY.search(normalize(right["title"])):
        if delta > timedelta(hours=12) or left_time.astimezone(DAMASCUS).date() != right_time.astimezone(DAMASCUS).date():
            return 0
    common = title_words[a] & title_words[b]
    combined = title_words[a] | title_words[b]
    score = sum(weights[word] for word in common) / max(1, sum(weights[word] for word in combined))
    support = len((title_words[a] & body_words[b]) | (title_words[b] & body_words[a]))
    if (len(common) >= 3 and score >= .27) or (len(common) >= 2 and score >= .18 and support >= 5):
        return score + min(support, 10) * .015
    return 0


def cluster(rows):
    titles = {a["url"]: tokenize(a["title"]) for a in rows}
    bodies = {a["url"]: tokenize(a["summary"]) for a in rows}
    counts = Counter(word for words in titles.values() for word in words)
    weights = {word: 1 + math.log((len(rows) + 1) / (count + 1)) for word, count in counts.items()}
    pairs = []
    for index, left in enumerate(rows):
        for right in rows[index + 1:]:
            score = pair_score(left, right, titles, bodies, weights)
            if score:
                pairs.append((score, left, right))
    used, groups = set(), []
    for score, left, right in sorted(pairs, key=lambda pair: (pair[0], pair[1]["published"]), reverse=True):
        if left["url"] in used or right["url"] in used:
            continue
        # AICODE-NOTE: Require the third source to match both anchors to avoid
        # accidentally chaining separate developments into one event.
        candidates = []
        for article in rows:
            if article["url"] in used or article["publisher"] in {left["publisher"], right["publisher"]}:
                continue
            strength = min(pair_score(left, article, titles, bodies, weights),
                           pair_score(right, article, titles, bodies, weights))
            if strength:
                candidates.append((strength, article))
        group = [left, right]
        if candidates:
            group.append(max(candidates, key=lambda pair: pair[0])[1])
        used.update(article["url"] for article in group)
        groups.append(group)
    return sorted(groups, key=lambda group: max(a["published"] for a in group), reverse=True)


def source_text(article):
    if len(article["rss_text"]) >= 200:
        return article["rss_text"], "rss_content"
    try:
        host = urlsplit(article["url"]).hostname.removeprefix("www.")
        soup = BeautifulSoup(download(article["url"], host), "html.parser")
        for node in soup.select("nav, aside, footer, script, style, .related, .share, .advertisement"):
            node.decompose()
        for container in soup.select(CONTENT):
            paragraphs = [" ".join(p.get_text(" ", strip=True).split()) for p in container.find_all("p")]
            body = "\n".join(p for p in paragraphs if len(p) >= 35)
            if len(body) >= 180:
                return body, "article"
    except (OSError, ValueError):
        pass
    return article["summary"], "rss_summary"


def refresh(previous, analyze, configured_feeds, budget=2):
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = list(pool.map(lambda feed: safe_feed(feed, now), configured_feeds))
    feeds = [status for status, _ in batches]
    articles = {article["url"]: article for _, rows in batches for article in rows}
    cached = {article["url"]: article for event in previous["events"] for article in event["articles"]}
    groups = cluster(list(articles.values()))
    completed = 0
    # Start with the most recent groups that haven't been attempted yet.
    groups.sort(key=lambda group: all(a["url"] in cached for a in group))
    new_events = []
    new_urls = set()
    skipped = 0
    for group in groups:
        uncached = any(article["url"] not in cached or "error" in cached[article["url"]].get("analysis", {})
                       for article in group)
        if uncached and completed >= budget:
            skipped += 1
            continue
        if uncached:
            completed += 1
        rows = []
        for article in group:
            url = article["url"]
            if url in cached and "error" not in cached[url].get("analysis", {}):
                rows.append(cached[url])
                continue
            body, kind = source_text(article)
            excerpt = CONTROL.sub("", (body or article["title"])[:3000])
            result = {"error": "لم يتوفّر نص كافٍ للتحليل."}
            if len(excerpt) >= 55:
                result = analyze({"text": excerpt, "title": article["title"]})
            rows.append({key: article[key] for key in ("url", "publisher", "title", "published")}
                        | {"text_source": kind, "analysis": result})
        latest = max(rows, key=lambda row: row["published"])
        new_events.append({"title": latest["title"], "published": latest["published"], "articles": rows})
        new_urls.update(row["url"] for row in rows)
    for event in previous["events"]:
        if datetime.fromisoformat(event["published"]) >= now - WINDOW and not any(
            article["url"] in new_urls for article in event["articles"]
        ):
            new_events.append(event)
    return {"updated": now.isoformat(), "feeds": feeds, "article_count": len(articles),
            "discovered": list(articles.values()),
            "pending_count": skipped,
            "events": sorted(new_events, key=lambda event: event["published"], reverse=True)[:40]}


