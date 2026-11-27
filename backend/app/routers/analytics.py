from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.core.security import get_current_user, require_roles
from backend.app.models.entities import Ticket, Department, TicketHistory, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

@router.get("/overview")
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Ticket)
    if user.role == "employee":
        query = query.filter(Ticket.author_id == user.id)
    elif user.role == "executor":
        query = query.filter(Ticket.department_id == user.department_id)

    tickets = query.all()
    ticket_ids = [ticket.id for ticket in tickets]
    resolved = [ticket for ticket in tickets if ticket.status == "resolved"]
    durations = [
        (ticket.resolved_at - ticket.created_at).total_seconds() / 3600
        for ticket in resolved
        if ticket.resolved_at is not None
    ]
    reroutes = 0
    if ticket_ids:
        reroutes = db.query(func.count(TicketHistory.id)).filter(
            TicketHistory.ticket_id.in_(ticket_ids),
            TicketHistory.event_type == "rerouted",
        ).scalar() or 0
    return {
        "total_tickets": len(tickets),
        "open_tickets": len(tickets) - len(resolved),
        "resolved_tickets": len(resolved),
        "reroute_events": reroutes,
        "average_resolution_hours": sum(durations) / len(durations) if durations else None,
    }

@router.get("/departments")
def departments(user: User = Depends(require_roles("manager")), db: Session = Depends(get_db)):
    result = []
    for department in db.query(Department).order_by(Department.name).all():
        tickets = db.query(Ticket).filter(Ticket.department_id == department.id).all()
        resolved = [ticket for ticket in tickets if ticket.status == "resolved"]
        durations = [
            (ticket.resolved_at - ticket.created_at).total_seconds() / 3600
            for ticket in resolved
            if ticket.resolved_at is not None
        ]
        reroutes = db.query(func.count(TicketHistory.id)).join(
            Ticket, Ticket.id == TicketHistory.ticket_id
        ).filter(
            Ticket.department_id == department.id,
            TicketHistory.event_type == "rerouted",
        ).scalar() or 0
        result.append({
            "department_id": department.id,
            "department": department.name,
            "category": department.category,
            "tickets": len(tickets),
            "open_tickets": len(tickets) - len(resolved),
            "resolved_tickets": len(resolved),
            "reroute_events": reroutes,
            "average_resolution_hours": sum(durations) / len(durations) if durations else None,
        })
    return result


@router.get("/activity")
def activity(
    days: int = Query(default=7, ge=1, le=90),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start_date = datetime.now(timezone.utc).date() - timedelta(days=days - 1)
    query = db.query(Ticket)
    if user.role == "employee":
        query = query.filter(Ticket.author_id == user.id)
    elif user.role == "executor":
        query = query.filter(Ticket.department_id == user.department_id)
    tickets = query.all()
    result = []
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        created = resolved = 0
        for ticket in tickets:
            created_at = ticket.created_at
            resolved_at = ticket.resolved_at
            if created_at and created_at.date() == day:
                created += 1
            if resolved_at and resolved_at.date() == day:
                resolved += 1
        result.append({"date": day.isoformat(), "created": created, "resolved": resolved})
    return result
