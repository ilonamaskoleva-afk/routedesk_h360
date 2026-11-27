from datetime import datetime
from pydantic import BaseModel, Field

class LoginIn(BaseModel):
    email: str
    password: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class ClassifyIn(BaseModel):
    text: str = Field(min_length=5, max_length=5000)

class ClassifyOut(BaseModel):
    category: str
    department: str
    confidence: float
    model_name: str
    needs_review: bool

class TicketCreate(BaseModel):
    description: str = Field(min_length=5, max_length=5000)
    priority: str = "normal"
    use_ai: bool = True
    category: str | None = Field(default=None, min_length=1, max_length=100)

class TicketAction(BaseModel):
    reason: str = ""

class TicketReroute(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)

class TicketOut(BaseModel):
    id: int
    description: str
    category: str
    priority: str
    status: str
    department: str | None
    confidence: float | None
    author_id: int
    assignee_id: int | None
    created_at: datetime
    resolved_at: datetime | None
    class Config:
        from_attributes = True

class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    department_id: int | None
