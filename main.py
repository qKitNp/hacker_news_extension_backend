from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import db_models
from helpers import get_top_stories, get_story, summarize_story
from rate_limiter import IPRateLimiter
import logging
import random

logger = logging.getLogger("hn_backend")
logging.basicConfig(level=logging.INFO)

# Create tables
db_models.Base.metadata.create_all(bind=engine)

app = FastAPI()

NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Per-IP rate limiter: 1000 requests per minute per IP
ip_limiter = IPRateLimiter(max_requests=1000, window_seconds=60.0)

@app.middleware("http")
async def rate_limit_and_no_cache_middleware(request: Request, call_next):
    ip = request.client.host if request.client else "unknown"
    if not ip_limiter.is_allowed(ip):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. 1000 requests per minute per IP."},
            headers=NO_CACHE_HEADERS,
        )
    response = await call_next(request)
    for key, value in NO_CACHE_HEADERS.items():
        response.headers[key] = value
    return response

# Track background processing state
_bg_running = False
_bg_story_ids = []
_bg_processed = 0

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _process_stories(limit: int):
    """Background task: fetch and summarize top stories."""
    global _bg_running, _bg_story_ids, _bg_processed
    _bg_running = True
    _bg_processed = 0
    db = SessionLocal()
    try:
        story_ids = get_top_stories(limit=limit)
        _bg_story_ids = story_ids
        logger.info(f"Processing {len(story_ids)} stories in background...")

        for story_id in story_ids:
            existing = db.query(db_models.Story).filter(db_models.Story.id == story_id).first()
            if existing:
                continue

            story_data = get_story(story_id)
            summarize_story(story_data)
            story_dict = story_data.dict(exclude={'kids', 'parts'})
            db_story = db_models.Story(**story_dict)
            db.merge(db_story)
            db.commit()
            _bg_processed += 1
            logger.info(f"Processed story {story_id} ({_bg_processed}/{len(story_ids)} new)")

        logger.info(f"Done. Processed {_bg_processed} new stories.")
    except Exception as e:
        db.rollback()
        logger.error(f"Background processing error: {e}")
    finally:
        db.close()
        _bg_running = False

@app.post("/update_db")
def update_db(limit: int = 100, background_tasks: BackgroundTasks = None):
    global _bg_running
    if _bg_running:
        return {
            "message": "Processing already in progress.",
            "processed_so_far": _bg_processed,
            "total_to_process": len(_bg_story_ids),
        }
    background_tasks.add_task(_process_stories, limit)
    return {
        "message": f"Started background processing of up to {limit} top stories (max 12/min rate-limited).",
    }

@app.get("/status")
def update_status():
    global _bg_running, _bg_processed, _bg_story_ids
    return {
        "running": _bg_running,
        "processed": _bg_processed,
        "total": len(_bg_story_ids),
        "story_ids": _bg_story_ids,
    }

def _story_to_dict(s: db_models.Story) -> dict:
    return {
        "id": s.id,
        "deleted": s.deleted,
        "type": s.type,
        "by": s.by,
        "time": s.time,
        "text": s.text,
        "dead": s.dead,
        "poll": s.poll,
        "url": s.url,
        "score": s.score,
        "title": s.title,
        "descendants": s.descendants,
        "summary": s.summary,
    }


@app.get("/")
def read_root():
    return {"message": "Hacker News Summarizer Backend"}

@app.get("/random")
def get_random_story(exclude: str | None = None, db: Session = Depends(get_db)):
    # Prefer recent summarized stories so each new-tab request can differ.
    q = db.query(db_models.Story).filter(
        db_models.Story.summary.isnot(None),
        db_models.Story.summary != "",
    )
    if exclude:
        ids = [int(x) for x in exclude.split(",") if x.strip().isdigit()]
        if ids:
            q = q.filter(db_models.Story.id.notin_(ids))

    latest_stories = q.order_by(db_models.Story.time.desc()).limit(500).all()

    if not latest_stories:
        latest_stories = (
            db.query(db_models.Story).order_by(db_models.Story.time.desc()).limit(100).all()
        )

    if not latest_stories:
        raise HTTPException(status_code=404, detail="No stories found")

    return _story_to_dict(random.choice(latest_stories))


@app.get("/latest_summaries")
def get_latest_summaries(limit: int = 10, db: Session = Depends(get_db)):
    # Graceful limit: cap at 100
    limit = min(limit, 100)
    if limit < 1:
        limit = 1

    latest_stories = db.query(db_models.Story).order_by(db_models.Story.time.desc()).limit(limit).all()

    if not latest_stories:
        raise HTTPException(status_code=404, detail="No stories found")

    return [
        {
            "id": s.id,
            "title": s.title,
            "url": s.url,
            "by": s.by,
            "time": s.time,
            "score": s.score,
            "descendants": s.descendants,
            "summary": s.summary,
        }
        for s in latest_stories
    ]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)