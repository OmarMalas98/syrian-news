# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"كيف نقلوها؟" ("How did they report it?") compares how Syrian/Arabic outlets cover the same story. It pulls publisher RSS feeds, groups articles from different publishers into events, and has a local Jais model (via Ollama) extract a claim, speaker, place, status and framing from each article, each backed by a verbatim quote. The UI is in Arabic (RTL). User-facing error strings are Arabic. Code and comments are English.

No git repo, no test suite, no linter config.

## Layout: three generations of the same idea

- `outputs/`: the first pilot. `benchmark.py` scores Ollama models (qwen, gemma, Jais) on hand-labelled fare-change cases in `cases.json`. Results are in `*-results.json`.
- `app/`: a single-process prototype. `server.py` runs a stdlib HTTP server plus a background refresh thread and persists to `data/events.json`. Port 8765.
- `production/`: **the current app.** FastAPI + PostgreSQL + a separate worker, run with Docker Compose. Port 8770. Work here unless told otherwise.
- `work/`: scratch output (raw HTML, screenshots, logs, `.mjs` source-lead scripts). Not part of either app.

`app/ingestion.py` and `production/ingestion.py` started as copies and have drifted. The Jais prompt in `app/server.py` is duplicated in `production/model.py`. If you change matching or prompt logic, decide whether the prototype should change too.

## Commands

Production (run in `production/`; needs `POSTGRES_PASSWORD` in `.env` and Ollama on the host with the Jais model pulled):

```powershell
docker compose up -d --build
docker compose logs -f worker
docker compose down          # keeps the news_pgdata volume
```

- UI: http://127.0.0.1:8770. OpenAPI docs: `/docs`.
- Admin: `/admin`, HTTP Basic, user `admin`. It needs `NEWS_ADMIN_PASSWORD` in `.env`; without it the admin routes return 503.
- To import a legacy `events.json` snapshot, pipe it to `worker.py import`:
  `Get-Content -Raw -Encoding utf8 <path> | docker compose run --rm -T web python worker.py import`

Prototype (in `app/`): `python -m pip install -r requirements.txt`, then `python server.py`.

Benchmark (in `outputs/`): `python benchmark.py <ollama-model> <out.json>`.

Environment variables: `OLLAMA_URL`, `NEWS_JAIS_MODEL` (default `hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M`), `NEWS_REFRESH_SECONDS` (default 900, minimum 60), and `PG*`.

## Production architecture

The `web` and `worker` containers share one image (see the `Dockerfile` COPY list; **add any new module there**). Both call `database.migrate()` on startup. Migration means re-running `schema.sql`, which is all `CREATE ... IF NOT EXISTS`, under an advisory lock, then upserting the built-in `FEEDS` from `ingestion.py` into `feed_sources`. Schema changes must stay idempotent. There is no migration framework.

The worker loop in `worker.py`:
1. Takes `pg_try_advisory_lock(LOCK_ID)` so only one worker ingests at a time.
2. Loads the recent events from the database and builds a "previous snapshot" dict from them.
3. Calls `ingestion.refresh(previous, model.analyze, feeds)`. This is pure snapshot-in/snapshot-out code with no database access:
   - Fetches the feeds in parallel.
   - Keeps items from the last 7 days that mention Syria (the `SYRIA` regex).
   - Clusters them with `cluster()`: weighted title-token overlap between *different* publishers within 54h, at most 3 articles per event. A third article must match both anchor articles.
   - Analyzes at most `budget=2` new groups per pass. The rest are counted in `pending_count`, and the worker then reruns after 90s instead of the full interval.
4. Writes the result back with `database.save_snapshot()`.

An admin-added feed has status `pending`. While the worker sleeps it polls for pending feeds and wakes early when it finds one.

Analysis results are cached per article URL. Articles whose analysis holds an `error` key are retried on later passes.

`web` (`app.py`) only reads from the database, except for admin source creation. Static UI is in `public/`. `admin.html` sits outside `public/` so it is served only behind auth.

## Invariants to preserve

- **Outbound fetches go through `publisher_http.download(url, allowed_host)`.** It is the SSRF guard. It allows HTTPS only and checks that the host resolves only to global IPs, then connects to the checked IP while keeping the hostname for SNI and certificate checks. It follows at most 4 redirects, each of which must stay on the publisher's domain (or its `www.` form). It also caps response size (6 MB) and total time (18s). Feed item links that leave the feed's domain are dropped.
- **Quote verification:** `model.review_evidence` blanks any `quote`/`framing_quote` that isn't an exact substring of the source text, and forces `status` into its fixed enum. The UI hides unmatched evidence.
- **Prompt-injection hygiene:** article text is treated as untrusted. `ingestion.CONTROL` strips Jais control tokens (`<|ifm|...`) from excerpts before prompting. Excerpts are capped at 3000 characters.
- The Jais call uses a raw prompt template with `<ifm|think_faster>` on `/api/generate`. An `AICODE-NOTE` explains why: the chat endpoint with JSON constraints timed out.
- Full article bodies are fetched for analysis but never stored. Only metadata, analyses and excerpts go into the database.

`AICODE-NOTE` comments mark non-obvious decisions. Read them before changing nearby code.
