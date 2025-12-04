from sqlalchemy import Column, Integer, String, Boolean, Text
from database import Base

class Story(Base):
    __tablename__ = "stories"

    id = Column(Integer, primary_key=True, index=True)
    deleted = Column(Boolean, default=False)
    type = Column(String)
    by = Column(String, nullable=True)
    time = Column(Integer)
    text = Column(Text, nullable=True)
    dead = Column(Boolean, default=False)
    poll = Column(Integer, nullable=True)
    # Skipping lists (kids, parts) for simplicity in SQLite
    url = Column(String, nullable=True)
    score = Column(Integer, default=0)
    title = Column(String, nullable=True)
    descendants = Column(Integer, default=0)
    summary = Column(Text, nullable=True)
