# كيف نقلوها؟ — How did they report it?

**Same story, different outlets.** This project collects Syrian and Arabic news from publisher RSS feeds. It groups articles from different outlets that cover the same event and shows them side by side, so readers can see how each outlet reported it.

For each article, a locally hosted [Jais](https://huggingface.co/IFM) model, served through [Ollama](https://ollama.com), extracts:

- **The main claim**, and who made it
- **Where** it happened
- **Status**: one of `review`, `proposed`, `unchanged`, `implemented` or `unclear`
- **One observable framing choice**, such as an emphasis or a choice of words

Each extracted point must be backed by a quote copied word for word from the article. Quotes that don't match the source text exactly are thrown away, and the UI shows nothing for them. The model is never asked to judge an outlet's ideology or to check whether an event really happened.

The interface is in Arabic and reads right to left.

## How it works

```
RSS feeds ──► fetch (HTTPS, publisher domain only) ──► filter: Syria-related, last 7 days
          ──► cluster: matching headlines across different publishers, ≤54h apart, up to 3 per event
          ──► fetch article text ──► Jais via Ollama ──► verify quotes ──► PostgreSQL ──► web UI
```

- **Matching:** events are matched by weighted overlap of headline words. A third article joins an event only if it matches both of the first two, so separate stories don't get chained into one.
- **Fetching:** every request goes through an SSRF-safe fetcher. It accepts HTTPS only, checks that the publisher's domain resolves only to public IP addresses, keeps redirects on the same domain, and caps both size and time.
- **Storage:** full article text is fetched for analysis but never stored. The database keeps only metadata, model results and quoted excerpts.
- **Limits:** automatic matching can miss stories or merge different ones. Several outlets reporting the same thing are not treated as independent confirmation.

## Repository layout

| Folder | What it is |
| --- | --- |
| [`production/`](production/) | **The main app.** FastAPI + PostgreSQL + a background worker, run with Docker Compose, with an admin page for adding RSS sources. |
| [`app/`](app/) | An earlier single-process prototype that stores results in a JSON file. |
| [`outputs/`](outputs/) | The first pilot: a benchmark of small local models (Qwen, Gemma, Jais) on hand-labelled news snippets. |

## Quick start (production)

**You need:**

- Docker with Docker Compose
- [Ollama](https://ollama.com) running on the host, with the Jais model pulled:

```powershell
ollama pull hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M
```

**Steps:**

1. Create `production/.env` by copying [`production/.env.example`](production/.env.example), then set strong passwords:

   ```env
   POSTGRES_PASSWORD=change-me
   NEWS_ADMIN_PASSWORD=change-me
   ```

2. Start the stack:

   ```powershell
   cd production
   docker compose up -d --build
   docker compose logs -f worker
   ```

3. Open the app:

   - The site is at http://127.0.0.1:8770
   - The API docs are at http://127.0.0.1:8770/docs
   - The admin page for adding RSS feeds is at http://127.0.0.1:8770/admin. Sign in as user `admin` with `NEWS_ADMIN_PASSWORD`.

The worker checks the feeds every 15 minutes and analyses up to two new events per pass. When a backlog builds up, it runs more often until it catches up. The database is kept in the `news_pgdata` Docker volume, so `docker compose down` doesn't delete your data.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | *(required)* | Password for the database |
| `NEWS_ADMIN_PASSWORD` | *(empty: admin page off)* | Password for the admin page |
| `OLLAMA_URL` | `http://host.docker.internal:11434` | Ollama server to use |
| `NEWS_JAIS_MODEL` | `hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M` | Model to run |
| `NEWS_REFRESH_SECONDS` | `900` | Time between feed checks (minimum 60) |

### Importing a legacy snapshot

```powershell
Get-Content -Raw -Encoding utf8 'C:\path\to\events.json' |
    docker compose run --rm -T web python worker.py import
```

## Prototype and benchmark

```powershell
# Prototype: http://127.0.0.1:8765
cd app
python -m pip install -r requirements.txt
python server.py

# Model benchmark (needs Ollama)
cd outputs
python benchmark.py qwen2.5:3b qwen-results.json
```

## Deploying publicly

The Compose file publishes the web app on loopback only, and PostgreSQL has no published port. Before you expose the app to the internet:

- Put it behind TLS, especially the admin page.
- Store passwords in a proper secrets manager.
- Schedule database backups.
- Monitor the worker.

## Default sources

These feeds are set up out of the box:

- SANA
- Enab Baladi
- Syria TV
- Al-Watan
- Zaman al-Wasl
- Halab Today
- Syria Direct
- SNHR
- Al Jazeera (Syria-related items only)

You can add more from the admin page. All article content belongs to its publishers. This project links to the original articles and shows only short quotes from them.

## Model

Jais is released under Apache 2.0. It is downloaded separately through Ollama and isn't included in this repository.

## License

The code in this repository is released under the [MIT License](LICENSE). The license doesn't cover news content from publishers, which belongs to them.
