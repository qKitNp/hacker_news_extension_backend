# Architecture

## Runtime overview

```
                 ┌─────────────────────────────────────┐
                 │            FastAPI (main.py)         │
                 │  lifespan → periodic_updater (15m)   │
                 └───────────────┬─────────────────────┘
                                 │
           ┌─────────────────────┼─────────────────────┐
           ▼                     ▼                     ▼
    GET /latest_summaries   GET /status         POST /update_db
    GET /random             GET /               (manual backfill)
           │                     │                     │
           └──────────┬──────────┘                     │
                      ▼                                ▼
               SQLite (SQLAlchemy)              run_update_sync()
               database/hn_stories.db                  │
                      ▲                                │
                      │                     get_top_stories() ── HN Firebase
                      │                     get_story(id) ────── HN Firebase
                      │                     scrape_story_from_url()
                      │                     summarize_with_gemini / llms
                      └────────────────────────────────┘
```

## Request path (extension)

1. Extension calls `GET /latest_summaries?limit=100`.
2. `get_fresh_stories()` queries rows with non-empty `summary`, not dead/deleted.
3. Age filter: prefer last 36h; else 7d; else any summarized story.
4. Response is a list of plain dicts (`_story_to_public`), not ORM objects.

This path **does not** call LLMs. Latency is dominated by SQLite + JSON.

## Backfill path

`run_update_sync(limit)` (periodic or `POST /update_db`):

1. Load HN top story IDs.
2. For each id:
   - If row exists and has summary → refresh score/descendants from HN.
   - If row exists (even failed stub) → skip re-summarize.
   - Else fetch item → scrape URL (or use `text`) → LLM → `merge` into SQLite.
3. On hard failure, insert a stub with `summary=None` so the id isn’t hammered forever.
4. Global `_update_lock` ensures only one backfill runs at a time.

LLM work runs in a **thread pool executor** so the event loop keeps serving HTTP.

## Data model

`stories` table (`db_models.Story`): HN item fields + `summary` text.  
Lists like `kids` / `parts` are not persisted.

## External dependencies

| Service | Purpose |
|---------|---------|
| `hacker-news.firebaseio.com` | Top list + item metadata |
| Arbitrary story URLs | Article body scrape |
| Google Generative Language API | Default summarization |
| Hugging Face Inference / router | Alternate summarization |

## Failure modes

| Failure | Behavior |
|---------|----------|
| Scrape timeout / short body | Fall back to HN `text` if present; else fail → stub |
| LLM error | `summary=None`, stub stored |
| Empty DB | `/latest_summaries` → 404 |
| Overlapping update | Second call returns “already in progress” |
