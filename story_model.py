from typing import List, Optional, Literal
from pydantic import BaseModel

class Story(BaseModel):
    id: int
    deleted: bool = False
    type: Literal["job", "story", "comment", "poll", "pollopt"]
    by: Optional[str] = None
    time: int
    text: Optional[str] = None
    dead: bool = False
    poll: Optional[int] = None
    kids: List[int] = []
    url: Optional[str] = None
    score: int = 0
    title: Optional[str] = None
    parts: List[int] = []
    descendants: int = 0
    summary: Optional[str] = None
    
