# Дополнительно можно описать модели Pydantic (если нужно)
from pydantic import BaseModel
from typing import Optional

class Task(BaseModel):
    id: Optional[int]
    child_id: str
    subject: Optional[str]
    topic: Optional[str]
    task_text: str
    file_path: Optional[str]
    key_thoughts: Optional[str]
    full_explanation: Optional[str]