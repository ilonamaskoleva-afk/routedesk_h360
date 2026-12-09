from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from backend.app.database import get_db
from backend.app.models.entities import User, Ticket, TicketHistory, Department, AIPrediction, Notification
from backend.app.schemas.dto import TicketCreate, TicketOut, TicketAction, TicketReroute
from backend.app.core.security import get_current_user, require_roles
# classify_text здесь — fallback-версия: создание заявки не должно падать из-за модели.
from backend.app.services.classifier import (
    classify_text_with_fallback as classify_text,
    CATEGORIES,
    service_type_for,
)
from backend.app.services.dispatch import recommend_executor

router = APIRouter(prefix="/api/tickets", tags=["tickets"])
v1_router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])


def ticket_to_out(t: Ticket, recommended_assignee: dict | None = None):
    return TicketOut(
        id=t.id, description=t.description, category=t.category, priority=t.priority,
        service_type=service_type_for(t.category, t.description),
        status=t.status, department=t.department.name if t.department else None,
        confidence=t.confidence, author_id=t.author_id, assignee_id=t.assignee_id,
        source=t.source, quick_action_id=t.quick_action_id, sla_hours=t.sla_hours,
        location=t.location, device_id=t.device_id, suggested_priority=t.suggested_priority,
        recommended_assignee=recommended_assignee,
        created_at=t.created_at, updated_at=t.updated_at, resolved_at=t.resolved_at
    )

def ensure_ticket_access(ticket: Ticket, user: User) -> None:
    """Автор, исполнитель своего отдела или руководитель имеют доступ к заявке."""
    if user.role == "manager":
        return
    if user.role == "executor":
        if ticket.department_id is not None and ticket.department_id == user.department_id:
            return
        raise HTTPException(status_code=403, detail="Ticket belongs to another department")
    if user.role == "employee" and ticket.author_id == user.id:
        return
    raise HTTPException(status_code=403, detail="Access to this ticket is denied")

def notify_department(db: Session, ticket: Ticket, department: Department, event_type: str, message: str):
    recipients = db.query(User).filter(or_(
        and_(User.role == "executor", User.department_id == department.id),
        and_(User.role == "manager", or_(
            User.department_id == department.id,
            User.department_id.is_(None),
        )),
    )).all()
    for recipient in recipients:
        if recipient.id != ticket.author_id:
            db.add(Notification(
                user_id=recipient.id,
                ticket_id=ticket.id,
                event_type=event_type,
                message=message,
            ))


def notify_author(db: Session, ticket: Ticket, event_type: str, message: str):
    db.add(Notification(
        user_id=ticket.author_id,
        ticket_id=ticket.id,
        event_type=event_type,
        message=message,
    ))


def notify_assignee(db: Session, ticket: Ticket, assignee_id: int):
    if assignee_id != ticket.author_id:
        db.add(Notification(
            user_id=assignee_id,
            ticket_id=ticket.id,
            event_type="ticket_assigned",
            message=f"Вам назначена заявка №{ticket.id}.",
        ))


@router.post("", response_model=TicketOut)
@v1_router.post("", response_model=TicketOut)
def create_ticket(data: TicketCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.priority not in {"low", "normal", "high", "urgent"}:
        raise HTTPException(status_code=422, detail="Invalid priority")

    if data.category is not None and data.category not in CATEGORIES:
        raise HTTPException(status_code=422, detail="Invalid category")
    if data.source not in {None, "quick_action", "quick_action_modified", "text_input", "ai_classified"}:
        raise HTTPException(status_code=422, detail="Invalid ticket source")
    if data.source in {"quick_action", "quick_action_modified"} and (
        not data.quick_action_id or data.category is None
    ):
        raise HTTPException(status_code=422, detail="Quick action requires an action id and category")

    prediction = None
    is_quick_action = data.source == "quick_action"
    should_classify = not is_quick_action and (
        data.use_ai or data.source in {"quick_action_modified", "text_input", "ai_classified"}
    )
    if should_classify:
        prediction = classify_text(data.description)
        if prediction["request_status"] == "off_topic":
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "off_topic",
                    "message": prediction["request_message"],
                },
            )
    predicted_category = prediction.get("category") if prediction else None
    category = data.category or (
        predicted_category if predicted_category in CATEGORIES else "IT"
    )
    department = db.query(Department).filter(Department.category == category).first()
    if data.category is not None and not department:
        raise HTTPException(status_code=422, detail="No department configured for category")

    ticket = Ticket(
        author_id=user.id, description=data.description, category=category,
        priority=data.priority, status="new", department_id=department.id if department else None,
        confidence=prediction["confidence"] if prediction else None,
        suggested_priority=prediction.get("suggested_priority") if prediction else None,
        source=data.source or ("ai_classified" if data.use_ai else "text_input"),
        quick_action_id=data.quick_action_id,
        sla_hours=data.sla_hours,
        location=data.location,
        device_id=data.device_id,
    )
    db.add(ticket)
    db.flush()
    details = "Заявка создана"
    if data.category is not None:
        details += f"; категория подтверждена пользователем: {data.category}"
        if prediction and prediction["category"] != data.category:
            details += f"; AI предложил: {prediction['category']}"
    elif prediction and category == predicted_category:
        if prediction["request_status"] == "needs_clarification":
            details += f"; предварительная категория AI: {category}, требуется проверка"
    else:
        details += f"; временная категория для первичной маршрутизации: {category}"
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=user.id, event_type="created", details=details))
    if department:
        notify_department(
            db,
            ticket,
            department,
            "ticket_created",
            f"Новая заявка №{ticket.id} направлена в подразделение «{department.name}».",
        )
    if prediction:
        db.add(AIPrediction(ticket_id=ticket.id, text_hash=prediction["text_hash"],
            predicted_category=prediction["category"], confidence=prediction["confidence"], model_name=prediction["model_name"]))
        if department:
            db.add(TicketHistory(ticket_id=ticket.id, actor_id=None, event_type="routed",
                details=f"Предварительно направлена: {department.name}"))
    elif is_quick_action and department:
        db.add(TicketHistory(
            ticket_id=ticket.id, actor_id=None, event_type="routed",
            details=f"Направлена по быстрому шаблону: {department.name}",
        ))
    db.commit()
    db.refresh(ticket)
    return ticket_to_out(ticket, recommend_executor(db, ticket.department_id))

@router.get("", response_model=list[TicketOut])
def list_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Ticket)
    if user.role == "employee":
        query = query.filter(Ticket.author_id == user.id)
    elif user.role == "executor":
        query = query.filter(Ticket.department_id == user.department_id)
    tickets = query.order_by(Ticket.created_at.desc()).all()
    recommendations = {}
    if user.role == "manager":
        for department_id in {ticket.department_id for ticket in tickets if ticket.department_id}:
            recommendations[department_id] = recommend_executor(db, department_id)
    return [
        ticket_to_out(ticket, recommendations.get(ticket.department_id))
        for ticket in tickets
    ]

@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    ensure_ticket_access(t, user)
    recommendation = recommend_executor(db, t.department_id) if user.role == "manager" else None
    return ticket_to_out(t, recommendation)

@router.post("/{ticket_id}/assign", response_model=TicketOut)
def assign(ticket_id: int, data: TicketAction, user: User = Depends(require_roles("executor", "manager")), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t: raise HTTPException(status_code=404, detail="Ticket not found")
    if t.status == "resolved":
        raise HTTPException(status_code=409, detail="Resolved tickets cannot be assigned")
    if user.role == "executor":
        if t.department_id != user.department_id:
            raise HTTPException(status_code=403, detail="Ticket belongs to another department")
        if data.assignee_id is not None and data.assignee_id != user.id:
            raise HTTPException(status_code=403, detail="Executors can only accept tickets for themselves")
        assignee_id = user.id
    else:
        assignee_id = data.assignee_id
        if assignee_id is None:
            recommendation = recommend_executor(db, t.department_id)
            assignee_id = recommendation["executor_id"] if recommendation else None
        assignee = db.get(User, assignee_id) if assignee_id is not None else None
        if not assignee or assignee.role != "executor" or assignee.department_id != t.department_id:
            raise HTTPException(status_code=422, detail="Choose an executor in the ticket's department")
    t.assignee_id = assignee_id
    t.status = "in_progress"
    assignee = db.get(User, assignee_id)
    details = data.reason or "Принята в работу"
    if user.role == "manager":
        details = f"Назначена руководителем: {assignee.full_name}"
    db.add(TicketHistory(ticket_id=t.id, actor_id=user.id, event_type="assigned", details=details))
    notify_author(db, t, "ticket_assigned", f"Заявка №{t.id} принята в работу.")
    notify_assignee(db, t, assignee_id)
    db.commit(); db.refresh(t)
    return ticket_to_out(t, recommend_executor(db, t.department_id) if user.role == "manager" else None)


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
    notify_author(db, ticket, "ticket_rerouted", f"Заявка №{ticket.id} перенаправлена в «{department.name}».")
    notify_department(
        db,
        ticket,
        department,
        "ticket_routed",
        f"Заявка №{ticket.id} перенаправлена в подразделение «{department.name}».",
    )
    db.commit()
    db.refresh(ticket)
    return ticket_to_out(ticket)


@router.post("/{ticket_id}/resolve", response_model=TicketOut)
def resolve(ticket_id: int, data: TicketAction, user: User = Depends(require_roles("executor", "manager")), db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t: raise HTTPException(status_code=404, detail="Ticket not found")
    ensure_ticket_access(t, user)
    if t.status == "resolved":
        raise HTTPException(status_code=409, detail="Ticket is already resolved")
    if t.status != "in_progress":
        raise HTTPException(status_code=409, detail="Only tickets in progress can be resolved")
    t.status = "resolved"
    t.resolved_at = datetime.now(timezone.utc)
    db.add(TicketHistory(ticket_id=t.id, actor_id=user.id, event_type="resolved", details=data.reason or "Заявка решена"))
    notify_author(db, t, "ticket_resolved", f"Заявка №{t.id} решена.")
    db.commit(); db.refresh(t)
    return ticket_to_out(t)
