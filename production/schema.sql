CREATE TABLE IF NOT EXISTS publishers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE,
    feed_url text,
    feed_status text,
    feed_count integer
);
CREATE TABLE IF NOT EXISTS articles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    publisher_id bigint NOT NULL REFERENCES publishers,
    url text NOT NULL UNIQUE,
    title text NOT NULL,
    published_at timestamptz NOT NULL,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS feed_sources (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    publisher_id bigint NOT NULL REFERENCES publishers,
    url text NOT NULL UNIQUE,
    kind text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'pending',
    item_count integer NOT NULL DEFAULT 0,
    checked_at timestamptz
);
CREATE INDEX IF NOT EXISTS articles_published_idx ON articles (published_at DESC);
CREATE TABLE IF NOT EXISTS analyses (
    article_id bigint PRIMARY KEY REFERENCES articles,
    text_source text NOT NULL,
    model text NOT NULL,
    result jsonb NOT NULL CHECK (jsonb_typeof(result) = 'object'),
    analyzed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL,
    published_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS events_published_idx ON events (published_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS event_articles (
    event_id bigint NOT NULL REFERENCES events,
    article_id bigint NOT NULL UNIQUE REFERENCES articles,
    PRIMARY KEY (event_id, article_id)
);
CREATE TABLE IF NOT EXISTS ingestion_state (
    id boolean PRIMARY KEY DEFAULT true CHECK (id),
    updated_at timestamptz,
    started_at timestamptz,
    article_count integer NOT NULL DEFAULT 0,
    pending_count integer NOT NULL DEFAULT 0,
    error text
);
INSERT INTO ingestion_state (id) VALUES (true) ON CONFLICT DO NOTHING;
