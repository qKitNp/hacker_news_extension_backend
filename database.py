from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

# Ensure the SQLite directory exists (fresh clones / containers)
Path("database").mkdir(parents=True, exist_ok=True)

DATABASE_URL = "sqlite:///./database/hn_stories.db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
