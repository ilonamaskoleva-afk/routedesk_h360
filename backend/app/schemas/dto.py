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


class ManagerAssistantQuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class ExecutorRecommendationOut(BaseModel):
    executor_id: int
    executor: str
    department_id: int | None
    assigned_tickets: int
    active_tickets: int
    completed_last_30_days: int
    resolution_sample_size_30d: int
    comparison_count: int
    average_resolution_hours: float | None
    score: int | None
    score_basis: dict[str, int]
    reason: str | None = None


class ClassifyOut(BaseModel):
    category: str | None
    service_type: str | None = None
    department: str
    department_id: int | None = None
    confidence: float
    model_name: str
    needs_review: bool
    request_status: str
    request_message: str | None = None
    clarifying_questions: list[str] = Field(default_factory=list)
    suggested_priority: str | None = None
    object: str | None = None
    location: str | None = None
    similarity_score: float | None = None
    score_margin: float | None = None
    recommended_assignee: ExecutorRecommendationOut | None = None

class TicketCreate(BaseModel):
    description: str = Field(min_length=5, max_length=5000)
    priority: str = "normal"
    use_ai: bool = True
    category: str | None = Field(default=None, min_length=1, max_length=100)
    source: str | None = Field(default=None, max_length=30)
    quick_action_id: str | None = Field(default=None, max_length=50)
    sla_hours: int | None = Field(default=None, ge=1, le=8760)
    location: str | None = Field(default=None, max_length=200)
    device_id: str | None = Field(default=None, max_length=100)

class TicketAction(BaseModel):
    reason: str = ""
    assignee_id: int | None = None

class TicketReroute(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)

class TicketOut(BaseModel):
    id: int
    description: str
    category: str
    service_type: str | None = None
    priority: str
    suggested_priority: str | None = None
    status: str
    department: str | None
    confidence: float | None
    author_id: int
    assignee_id: int | None
    source: str
    quick_action_id: str | None
    sla_hours: int | None
    location: str | None
    device_id: str | None
    recommended_assignee: ExecutorRecommendationOut | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    class Config:
        from_attributes = True

class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    department_id: int | None

class NotificationOut(BaseModel):
    id: int
    ticket_id: int | None
    event_type: str
    message: str
    created_at: datetime
    read_at: datetime | None

    class Config:
        from_attributes = True
