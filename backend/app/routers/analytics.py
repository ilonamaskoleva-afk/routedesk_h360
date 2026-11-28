from collections import defaultdict
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.core.security import get_current_user, require_roles
from backend.app.models.entities import Ticket, Department, TicketHistory, User
from backend.app.services.dispatch import build_executor_scores, score_departments
from backend.app.services.problem_analytics import build_problem_insights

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
    department_list = db.query(Department).order_by(Department.name).all()
    tickets = db.query(Ticket).all()
    histories = db.query(TicketHistory).filter(TicketHistory.event_type == "rerouted").all()
    return score_departments(department_list, tickets, histories)


@router.get("/executors")
def executors(user: User = Depends(require_roles("manager")), db: Session = Depends(get_db)):
    workers = (
        db.query(User)
        .filter(User.role == "executor")
        .order_by(User.department_id, User.full_name)
        .all()
    )
    workers_by_department = defaultdict(list)
    for worker in workers:
        workers_by_department[worker.department_id].append(worker)

    worker_ids = [worker.id for worker in workers]
    tickets = (
        db.query(Ticket)
        .filter(Ticket.assignee_id.in_(worker_ids))
        .all()
        if worker_ids
        else []
    )
    departments_by_id = {
        department.id: department.name
        for department in db.query(Department).all()
    }
    tickets_by_assignee = defaultdict(list)
    for ticket in tickets:
        tickets_by_assignee[ticket.assignee_id].append(ticket)

    scores = []
    for department_workers in workers_by_department.values():
        department_tickets = [
            ticket
            for worker in department_workers
            for ticket in tickets_by_assignee[worker.id]
        ]
        scores.extend(build_executor_scores(department_workers, department_tickets))

    return [
        {
            **item,
            "department": departments_by_id.get(item["department_id"]),
        }
        for item in scores
    ]


@router.get("/problems")
def problems(
    days: int = Query(default=90, ge=1, le=365),
    user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    tickets = db.query(Ticket).filter(Ticket.created_at >= cutoff).all()
    ticket_ids = [ticket.id for ticket in tickets]
    rerouted_ticket_ids = set()
    if ticket_ids:
        rerouted_ticket_ids = {
            history.ticket_id
            for history in db.query(TicketHistory).filter(
                TicketHistory.ticket_id.in_(ticket_ids),
                TicketHistory.event_type == "rerouted",
            ).all()
        }
    department_names = {
        department.id: department.name
        for department in db.query(Department).all()
    }
    return build_problem_insights(
        tickets,
        days=days,
        department_names=department_names,
        rerouted_ticket_ids=rerouted_ticket_ids,
    )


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
