# كيف نقلوها؟

Arabic news comparisons generated from publisher RSS feeds and local Jais. Start Ollama if needed, then run these commands in the app folder:

```powershell
python -m pip install -r requirements.txt
python server.py
```

Open http://127.0.0.1:8765. The first refresh starts at launch. Leave the terminal open for automatic refreshes.

The app checks nine RSS feeds, uses publisher-provided article text when available, and tries to extract article text from publisher pages when needed. If it only has a feed summary, the card identifies that limit. It looks for likely matches across distinct publishers using headline terms, descriptions, and publication dates. Jais drafts the comparison from up to 3,000 characters per source. Excerpts that fail exact matching are hidden. Automated matching can miss or combine stories, and the app does not treat multiple outlets as independent corroboration.

The worker checks for updates every 15 minutes and processes up to two new comparisons per pass. When a backlog exists it works through it at shorter intervals. Results persist in `data/events.json`. Optional environment variables include `NEWS_REFRESH_SECONDS`, `NEWS_PORT`, `NEWS_CACHE`, and `NEWS_JAIS_MODEL`. The service binds to localhost. The separately downloaded Jais model is Apache 2.0 and is not bundled.
