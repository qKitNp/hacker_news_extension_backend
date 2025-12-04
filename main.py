from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import db_models
from helpers import get_top_stories, get_story, summarize_story

# Create tables
db_models.Base.metadata.create_all(bind=engine)

app = FastAPI()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/update_db")
def update_db(limit: int = 100, db: Session = Depends(get_db)):
    try:
        # Get top stories
        story_ids = get_top_stories(limit=limit)
        
        processed_count = 0
        for story_id in story_ids:
            # Check if story already exists
            existing_story = db.query(db_models.Story).filter(db_models.Story.id == story_id).first()
            if existing_story:
                continue

            # Fetch story details
            story_data = get_story(story_id)
            
            # Summarize
            summarize_story(story_data)
            
            # Convert to DB model
            # Exclude list fields that are not in the DB model
            story_dict = story_data.dict(exclude={'kids', 'parts'})
            
            # Create or update
            # We use merge to handle upserts (updates if id exists)
            db_story = db_models.Story(**story_dict)
            db.merge(db_story)
            
            processed_count += 1
            
            db.commit()
        return {"message": f"Successfully processed {processed_count} stories.", "ids": story_ids}
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

import random

@app.get("/")
def read_root():
    return {"message": "Hacker News Summarizer Backend"}

@app.get("/random")
def get_random_story(db: Session = Depends(get_db)):
    # Get latest 100 stories ordered by time descending
    latest_stories = db.query(db_models.Story).order_by(db_models.Story.time.desc()).limit(100).all()
    
    if not latest_stories:
        raise HTTPException(status_code=404, detail="No stories found")
        
    return random.choice(latest_stories)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)