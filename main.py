"""
Hacker News summarizer API.

Keeps a local SQLite cache of top-story summaries and serves them to the
new-tab extension. A background loop continually backfills missing summaries
from the current HN top list so the frontend stays fresh.
"""

from __future__ import annotations

import asyncio
import random
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

import db_models
from database import SessionLocal, engine
from helpers import get_story, get_top_stories, summarize_story

# Prefer stories this fresh when serving the extension
PREFERRED_MAX_AGE_SECONDS = 36 * 60 * 60  # 36 hours
# Hard fallback window before we serve anything with a summary
FALLBACK_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # 7 days
# How often the auto-updater polls HN top stories
UPDATE_INTERVAL_SECONDS = 15 * 60  # 15 minutes
# How many top stories to consider each cycle
DEFAULT_UPDATE_LIMIT = 100


db_models.Base.metadata.create_all(bind=engine)

update_state: dict[str, Any] = {
    "running": False,
    "processed": 0,
    "total": 0,
    "story_ids": [],
    "skipped_existing": 0,
    "failed": 0,
    "started_at": None,
    "last_finished_at": None,
    "last_error": None,
}
_update_lock = threading.Lock()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _story_to_public(story: db_models.Story) -> dict[str, Any]:
    return {
        "id": story.id,
        "title": story.title,
        "url": story.url,
        "by": story.by,
        "time": story.time,
        "score": story.score or 0,
        "descendants": story.descendants or 0,
        "summary": story.summary,
        "type": story.type,
    }


def _query_stories_with_summaries(
    db: Session,
    *,
    limit: int,
    max_age_seconds: int | None = None,
) -> list[db_models.Story]:
    query = (
        db.query(db_models.Story)
        .filter(db_models.Story.summary.isnot(None))
        .filter(db_models.Story.summary != "")
        .filter(db_models.Story.dead.isnot(True))
        .filter(db_models.Story.deleted.isnot(True))
    )

    if max_age_seconds is not None:
        cutoff = int(time.time()) - max_age_seconds
        query = query.filter(db_models.Story.time >= cutoff)

    return query.order_by(db_models.Story.time.desc()).limit(limit).all()


def get_fresh_stories(db: Session, limit: int = 100) -> list[db_models.Story]:
    """Return recent summarized stories, with graceful age fallbacks."""
    stories = _query_stories_with_summaries(
        db, limit=limit, max_age_seconds=PREFERRED_MAX_AGE_SECONDS
    )
    if len(stories) >= min(10, limit):
        return stories

    stories = _query_stories_with_summaries(
        db, limit=limit, max_age_seconds=FALLBACK_MAX_AGE_SECONDS
    )
    if stories:
        return stories

    # Last resort: anything with a summary
    return _query_stories_with_summaries(db, limit=limit, max_age_seconds=None)


def run_update_sync(limit: int = DEFAULT_UPDATE_LIMIT) -> dict[str, Any]:
    """Fetch current HN top stories and summarize any we don't already have."""
    if not _update_lock.acquire(blocking=False):
        return {"message": "Update already in progress", **_public_status()}

    update_state.update(
        {
            "running": True,
            "processed": 0,
            "total": 0,
            "story_ids": [],
            "skipped_existing": 0,
            "failed": 0,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "last_error": None,
        }
    )

    db = SessionLocal()
    try:
        story_ids = get_top_stories(limit=limit)
        update_state["total"] = len(story_ids)
        update_state["story_ids"] = story_ids

        for story_id in story_ids:
            existing = (
                db.query(db_models.Story)
                .filter(db_models.Story.id == story_id)
                .first()
            )
            if existing:
                # Already attempted (success or fail). Refresh score if we have a summary.
                if existing.summary:
                    try:
                        live = get_story(story_id)
                        existing.score = live.score
                        existing.descendants = live.descendants
                        db.commit()
                    except Exception as e:
                        print(f"Score refresh failed for {story_id}: {e}")
                        db.rollback()
                update_state["skipped_existing"] += 1
                continue

            try:
                story_data = get_story(story_id)

                # Skip non-content items
                if story_data.type not in ("story", "job"):
                    continue
                if story_data.dead or story_data.deleted:
                    continue

                summarize_story(story_data)

                # Persist either way so we don't re-scrape the same URL every cycle
                story_dict = story_data.dict(exclude={"kids", "parts"})
                db.merge(db_models.Story(**story_dict))
                db.commit()

                if story_data.summary:
                    update_state["processed"] += 1
                else:
                    update_state["failed"] += 1
            except Exception as e:
                print(f"Failed processing story {story_id}: {e}")
                db.rollback()
                update_state["failed"] += 1
                update_state["last_error"] = str(e)
                # Record a stub so we don't hammer the same failing id forever
                try:
                    db.merge(
                        db_models.Story(
                            id=story_id,
                            type="story",
                            time=int(time.time()),
                            title=f"(failed) {story_id}",
                            summary=None,
                        )
                    )
                    db.commit()
                except Exception:
                    db.rollback()

        return {
            "message": (
                f"Processed {update_state['processed']} new stories "
                f"(skipped {update_state['skipped_existing']}, "
                f"failed {update_state['failed']})."
            ),
            **_public_status(),
        }
    except Exception as e:
        update_state["last_error"] = str(e)
        raise
    finally:
        update_state["running"] = False
        update_state["last_finished_at"] = datetime.now(timezone.utc).isoformat()
        db.close()
        _update_lock.release()


def _public_status() -> dict[str, Any]:
    return {
        "running": update_state["running"],
        "processed": update_state["processed"],
        "total": update_state["total"],
        "story_ids": update_state["story_ids"],
        "skipped_existing": update_state["skipped_existing"],
        "failed": update_state["failed"],
        "started_at": update_state["started_at"],
        "last_finished_at": update_state["last_finished_at"],
        "last_error": update_state["last_error"],
    }


async def periodic_updater():
    # Small delay so the server can finish booting and accept health checks
    await asyncio.sleep(10)
    while True:
        try:
            if not update_state["running"]:
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(
                    None, run_update_sync, DEFAULT_UPDATE_LIMIT
                )
        except Exception as e:
            update_state["last_error"] = str(e)
            print(f"Periodic update failed: {e}")
        await asyncio.sleep(UPDATE_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(periodic_updater())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=lifespan)


@app.post("/update_db")
async def update_db(limit: int = DEFAULT_UPDATE_LIMIT):
    """Kick off (or report) a DB backfill against the current HN top list."""
    if update_state["running"]:
        return {"message": "Update already in progress", **_public_status()}

    loop = asyncio.get_running_loop()
    # Run in executor so the HTTP response isn't held open for minutes
    loop.run_in_executor(None, run_update_sync, limit)
    # Give the worker a tick to flip running=True
    await asyncio.sleep(0.05)
    return {"message": "Update started", **_public_status()}


@app.get("/status")
def update_status():
    status = _public_status()
    # Helpful freshness signal for ops / debugging
    db = SessionLocal()
    try:
        newest = (
            db.query(db_models.Story)
            .filter(db_models.Story.summary.isnot(None))
            .filter(db_models.Story.summary != "")
            .order_by(db_models.Story.time.desc())
            .first()
        )
        if newest and newest.time:
            status["newest_story_time"] = newest.time
            status["newest_story_age_hours"] = round(
                (time.time() - newest.time) / 3600, 1
            )
            status["newest_story_title"] = newest.title
        else:
            status["newest_story_time"] = None
            status["newest_story_age_hours"] = None
            status["newest_story_title"] = None

        status["summarized_count"] = (
            db.query(db_models.Story)
            .filter(db_models.Story.summary.isnot(None))
            .filter(db_models.Story.summary != "")
            .count()
        )
    finally:
        db.close()
    return status


@app.get("/")
def read_root():
    return {"message": "Hacker News Summarizer Backend"}


@app.get("/random")
def get_random_story(db: Session = Depends(get_db)):
    stories = get_fresh_stories(db, limit=100)
    if not stories:
        raise HTTPException(status_code=404, detail="No stories found")
    return _story_to_public(random.choice(stories))


@app.get("/latest_summaries")
def get_latest_summaries(limit: int = 100, db: Session = Depends(get_db)):
    """Recent stories that already have summaries — what the extension consumes."""
    limit = max(1, min(limit, 200))
    stories = get_fresh_stories(db, limit=limit)
    if not stories:
        raise HTTPException(status_code=404, detail="No summarized stories found")
    return [_story_to_public(s) for s in stories]


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)
