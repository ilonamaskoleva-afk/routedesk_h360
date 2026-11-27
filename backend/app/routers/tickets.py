from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.entities import User, Ticket, TicketHistory, Department, AIPrediction
from backend.app.schemas.dto import TicketCreate, TicketOut, TicketAction, TicketReroute
from backend.app.core.security import get_current_user, require_roles
from backend.app.services.classifier import classify_text, ClassifierError, CATEGORIES

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


def ticket_to_out(t: Ticket):
    return TicketOut(
        id=t.id, description=t.description, category=t.category, priority=t.priority,
        status=t.status, department=t.department.name if t.department else None,
        confidence=t.confidence, author_id=t.author_id, assignee_id=t.assignee_id,
        created_at=t.created_at, resolved_at=t.resolved_at
    )

@router.post("", response_model=TicketOut)
def create_ticket(data: TicketCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.priority not in {"low", "normal", "high", "urgent"}:
        raise HTTPException(status_code=422, detail="Invalid priority")

    if data.category is not None and data.category not in CATEGORIES:
        raise HTTPException(status_code=422, detail="Invalid category")

    prediction = None
    if data.use_ai:
        try:
            prediction = classify_text(data.description)
        except ClassifierError as exc:
            if data.category is None:
                raise HTTPException(status_code=503, detail=str(exc))

    category = data.category or (prediction["category"] if prediction else "Не определена")
    department = db.query(Department).filter(Department.category == category).first()
    if data.category is not None and not department:
        raise HTTPException(status_code=422, detail="No department configured for category")

    ticket = Ticket(
        author_id=user.id, description=data.description, category=category,
        priority=data.priority, status="new", department_id=department.id if department else None,
        confidence=prediction["confidence"] if prediction and prediction["category"] == category else None,
    )
    db.add(ticket)
    db.flush()
    details = "Заявка создана"
    if data.category is not None:
        details += f"; категория подтверждена пользователем: {data.category}"
        if prediction and prediction["category"] != data.category:
            details += f"; AI предложил: {prediction['category']}"
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=user.id, event_type="created", details=details))
    if prediction:
        db.add(AIPrediction(ticket_id=ticket.id, text_hash=prediction["text_hash"],
            predicted_category=prediction["category"], confidence=prediction["confidence"], model_name=prediction["model_name"]))
        if department:
            db.add(TicketHistory(ticket_id=ticket.id, actor_id=None, event_type="routed",
                details=f"Предварительно направлена: {department.name}"))
    db.commit()
    db.refresh(ticket)
    return ticket_to_out(ticket)

@router.get("", response_model=list[TicketOut])
def list_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Ticket)
    if user.role == "employee":
        query = query.filter(Ticket.author_id == user.id)
    elif user.role == "executor":
        query = query.filter(Ticket.department_id == user.department_id)
    return [ticket_to_out(t) for t in query.order_by(Ticket.created_at.desc()).all()]

@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket_to_out(t)

@router.post("/{ticket_id}/assign", response_model=TicketOut)
def assign(ticket_id: int, data: TicketAction, user: User = Depends(require_roles("executor", "manager")), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t: raise HTTPException(status_code=404, detail="Ticket not found")
    t.assignee_id = user.id
    t.status = "in_progress"
    db.add(TicketHistory(ticket_id=t.id, actor_id=user.id, event_type="assigned", details=data.reason or "Принята в работу"))
    db.commit(); db.refresh(t)
    return ticket_to_out(t)


@router.post("/{ticket_id}/reroute", response_model=TicketOut)
def reroute(
    ticket_id: int,
    data: TicketReroute,
    user: User = Depends(require_roles("executor", "manager")),
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.status == "resolved":
        raise HTTPException(status_code=409, detail="Resolved tickets cannot be rerouted")
    if user.role == "executor" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=403, detail="Ticket belongs to another department")
    if data.category not in CATEGORIES:
        raise HTTPException(status_code=422, detail="Invalid category")

    department = db.query(Department).filter(Department.category == data.category).first()
    if not department:
        raise HTTPException(status_code=422, detail="No department configured for category")
    if department.id == ticket.department_id:
        raise HTTPException(status_code=422, detail="Choose a different department")

    previous_department = ticket.department.name if ticket.department else ticket.category
    ticket.category = department.category
    ticket.department_id = department.id
    ticket.assignee_id = None
    ticket.status = "new"
    ticket.confidence = None
    db.add(TicketHistory(
        ticket_id=ticket.id,
        actor_id=user.id,
        event_type="rerouted",
        details=f"{previous_department} → {department.name}; причина: {data.reason}",
    ))
    db.commit()
    db.refresh(ticket)
    return ticket_to_out(ticket)


@router.post("/{ticket_id}/resolve", response_model=TicketOut)
def resolve(ticket_id: int, data: TicketAction, user: User = Depends(require_roles("executor", "manager")), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t: raise HTTPException(status_code=404, detail="Ticket not found")
    t.status = "resolved"
    t.resolved_at = datetime.now(timezone.utc)
    db.add(TicketHistory(ticket_id=t.id, actor_id=user.id, event_type="resolved", details=data.reason or "Заявка решена"))
    db.commit(); db.refresh(t)
    return ticket_to_out(t)
