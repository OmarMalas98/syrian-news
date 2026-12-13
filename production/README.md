# كيف نقلوها؟

Arabic news coverage comparison with FastAPI, PostgreSQL, and a separate RSS/Jais worker. The web app talks to PostgreSQL. The worker fetches feeds and runs Jais through Ollama on the host.

## Run locally

Set `POSTGRES_PASSWORD` in a local `.env` file. Keep Ollama running with the Jais model installed.

```powershell
docker compose up -d --build
docker compose ps
docker compose logs -f worker
```

Open http://127.0.0.1:8770. The API documentation is at http://127.0.0.1:8770/docs. Set `OLLAMA_URL` in `.env` to use another private Ollama endpoint.

## Add RSS sources

Set a strong `NEWS_ADMIN_PASSWORD` in `.env` and recreate the web container. Open http://127.0.0.1:8770/admin and sign in as `admin` with that password. Enter the publisher name and its public HTTPS RSS URL. The worker picks up new entries automatically and records the check result in PostgreSQL. RSS entries and redirects must use the publisher domain or its www variant. Serve the admin area over HTTPS on any public deployment.

## Data

PostgreSQL stores publishers, discovered article metadata, event membership, model analyses, evidence excerpts, and ingestion status. The archive survives container restarts. Full article bodies are fetched for processing and are not stored. Search matches article titles, event titles, and publisher names. Results can be shared locally using their comparison URL.

To import an older snapshot, run this before starting the worker or between its cycles:

```powershell
Get-Content -Raw -Encoding utf8 'C:\path\to\events.json' |
    docker compose run --rm -T web python worker.py import
```

Database state lives in the named `news_pgdata` volume. `docker compose down` stops the stack and preserves that volume. For public deployment, use managed secrets, configure TLS in front of the API, schedule backups, and monitor the worker. The supplied Compose port binds to loopback and PostgreSQL has no published port.
