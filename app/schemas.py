from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class DataOut(BaseModel):
    id: int
    page_number: Optional[int]
    customer_name: Optional[str]
    consultant_name: Optional[str]
    skill: Optional[str]
    data: Optional[str]
    created_by: Optional[str]

    class Config:
        orm_mode = True


class DocumentOut(BaseModel):
    id: int
    filename: str
    uploaded_at: datetime
    pages: List[DataOut] = []

    class Config:
        orm_mode = True
