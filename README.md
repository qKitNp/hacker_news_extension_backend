# Hacker News Extension Backend

FastAPI service that **scrapes and summarizes Hacker News top stories**, stores them in SQLite, and serves a simple JSON API for the [Hacker Space](https://github.com/qKitNp/hacker_space) Chrome new-tab extension.

**Production:** [https://hn.tinkerers.space](https://hn.tinkerers.space)

| | |
|---|---|
| **Stack** | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| **Package manager** | [uv](https://github.com/astral-sh/uv) |
| **Companion UI** | [qKitNp/hacker_space](https://github.com/qKitNp/hacker_space) |
| **Privacy (extension)** | [Privacy policy](https://qkitnp.github.io/hacker-space-privacy/) |

---

## What it does

```
HN Firebase (top stories + items)
        │
        ▼
  scrape article URL (BeautifulSoup)
        │
        ▼
  LLM summary (Gemini / Hugging Face)
        │
        ▼
  SQLite cache (./database/hn_stories.db)
        │
        ▼
  GET /latest_summaries  →  Chrome extension new tab
```

A **background loop** (every 15 minutes) pulls the current HN top list, summarizes anything new, and refreshes scores on known items. The extension only needs already-summarized rows — it never waits on the LLM path at request time.

---

## Quick start

### 1. Prerequisites

- Python **3.11+**
- [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- API keys for summarization (see [Environment](#environment))

### 2. Install

```bash
git clone https://github.com/qKitNp/hacker_news_extension_backend.git
cd hacker_news_extension_backend
uv sync
```

### 3. Configure

```bash
cp .env.example .env
# edit .env and set GEMINI_API_KEY and/or HF_TOKEN
mkdir -p database
```

### 4. Run

```bash
uv run fastapi dev main.py --port 8080
# or production-style:
uv run fastapi run main.py --port 8080 --host 0.0.0.0
```

Open:

- Health/root: http://127.0.0.1:8080/
- Interactive docs: http://127.0.0.1:8080/docs
- Status: http://127.0.0.1:8080/status

Point the extension’s `API_URL` at your server if developing locally (see the frontend repo).

---

## Environment

| Variable | Required | Used by |
|----------|----------|---------|
| `GEMINI_API_KEY` | Yes for URL stories (default path) | `summarize_with_gemini` in `story_summarize.py` |
| `HF_TOKEN` | Yes for text-only / HF fallback path | `summarize_with_llms` / HF Inference |

Copy from `.env.example`. **Never commit `.env`.**

Default models (see `story_summarize.py`):

- Gemini-compatible OpenAI client → `gemma-3-27b` via Google Generative Language API
- Hugging Face router → `openai/gpt-oss-20b` for some text posts

Rate limiting is a simple `time.sleep` between calls so free tiers are less likely to 429.

---

## API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Liveness message |
| `GET` | `/latest_summaries?limit=100` | **Primary extension endpoint** — recent stories with summaries (limit 1–200) |
| `GET` | `/random` | One random fresh summarized story |
| `GET` | `/status` | Updater state + newest story age + summarized count |
| `POST` | `/update_db?limit=100` | Kick a backfill against HN top stories |

### Example: latest summaries

```bash
curl -s 'https://hn.tinkerers.space/latest_summaries?limit=3' | jq '.[0] | {id, title, score, summary}'
```

Public story shape:

```json
{
  "id": 12345678,
  "title": "Example",
  "url": "https://…",
  "by": "author",
  "time": 1710000000,
  "score": 142,
  "descendants": 40,
  "summary": "…",
  "type": "story"
}
```

### Freshness policy

When serving stories, the API prefers posts from the last **36 hours**. If too few are available, it falls back to **7 days**, then any summarized row.

### Security note: `POST /update_db`

This endpoint is **unauthenticated**. Anyone who can reach the server can trigger scrapes and LLM spend. For public deploys:

- Put the API behind a reverse proxy and **block or protect** `POST /update_db`, or
- Bind it only to a private network / add auth before production use

The periodic updater still runs in-process without calling that route.

---

## Project layout

```
hacker_news_extension_backend/
├── main.py              # FastAPI app, routes, periodic updater
├── helpers.py           # HN fetch, scrape, summarize orchestration
├── story_summarize.py   # LLM clients (Gemini / Hugging Face)
├── story_model.py       # Pydantic HN item model
├── db_models.py         # SQLAlchemy Story table
├── database.py          # SQLite engine / sessions
├── Dockerfile           # uv + FastAPI container
├── pyproject.toml       # Dependencies
├── uv.lock              # Locked deps
├── .env.example         # Required env vars (no secrets)
└── database/            # SQLite file at runtime (gitignored)
```

---

## Docker

```bash
docker build -t hn-summarizer .
docker run --rm -p 8080:8080 \
  --env-file .env \
  -v "$(pwd)/database:/app/database" \
  hn-summarizer
```

Mount `database/` so the SQLite cache survives container restarts.

Image base: `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`. Entrypoint:

```text
fastapi run main.py --port 8080 --host 0.0.0.0
```

---

## Configuration knobs (`main.py`)

| Constant | Default | Meaning |
|----------|---------|---------|
| `PREFERRED_MAX_AGE_SECONDS` | 36h | Prefer serving these stories first |
| `FALLBACK_MAX_AGE_SECONDS` | 7d | Secondary window |
| `UPDATE_INTERVAL_SECONDS` | 15m | Background poll period |
| `DEFAULT_UPDATE_LIMIT` | 100 | Top-N HN stories per cycle |

Scraping / LLM limits in `helpers.py` / `story_summarize.py`:

| Constant | Default | Meaning |
|----------|---------|---------|
| `SCRAPE_TIMEOUT_SECONDS` | 15 | HTTP timeout for article pages |
| `MAX_CONTENT_CHARS` | 24_000 | Truncate page text before LLM |
| Sleep in Gemini path | ~4s | Free-tier RPM cushion |
| Sleep in HF path | ~2s | Rate cushion |

---

## Development

```bash
# sync deps
uv sync

# run with reload
uv run fastapi dev main.py --port 8080

# manual backfill (local only)
curl -X POST 'http://127.0.0.1:8080/update_db?limit=20'

# watch progress
curl -s http://127.0.0.1:8080/status | jq
```

`test_timeout.py` is a tiny manual scrape smoke test, not a full pytest suite.

### Coding notes

- Failed summarize attempts still insert a **stub row** so the same HN id is not retried every cycle.
- Existing rows with a summary get **score/descendant refresh** from HN Firebase.
- User-Agent identifies the bot: `HackerSpaceBot/1.0 (+https://hn.tinkerers.space; news summarizer)`.

---

## Open source & data

- **No API keys** belong in this repository. Use `.env` locally or your host’s secret store.
- The **SQLite DB is not shipped** in git (runtime artifact). Summaries you generate are your responsibility to host.
- Scraping third-party sites may be restricted by robots.txt / ToS — self-hosters should review targets and rate limits.
- This service does **not** store extension users’ bookmarks or settings; those stay in the browser (see the extension privacy policy).

---

## Related repos

| Repo | Role |
|------|------|
| [qKitNp/hacker_space](https://github.com/qKitNp/hacker_space) | Chrome extension (new tab UI) |
| [qKitNp/hacker-space-privacy](https://github.com/qKitNp/hacker-space-privacy) | Hosted privacy policy page |

---

## License

[MIT](./LICENSE) — free to use, modify, and distribute with attribution.
