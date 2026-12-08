from collections import defaultdict
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.database import get_db
from backend.app.core.config import settings
from backend.app.core.security import get_current_user, require_roles
from backend.app.models.entities import Ticket, Department, TicketHistory, User
from backend.app.schemas.dto import ManagerAssistantQuestionIn
from backend.app.services.dispatch import build_executor_scores, score_departments
from backend.app.services.manager_assistant import resolve_manager_intent
from backend.app.services.manager_llm import ManagerLLMError, generate_manager_answer
from backend.app.services.problem_analytics import build_problem_insights

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.post("/assistant/intent")
def manager_assistant_intent(
    data: ManagerAssistantQuestionIn,
    _user: User = Depends(require_roles("manager")),
):
    try:
        return resolve_manager_intent(data.question)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"Assistant language model unavailable: {exc}") from exc


@router.post("/assistant/chat")
def manager_assistant_chat(
    data: ManagerAssistantQuestionIn,
    _user: User = Depends(require_roles("manager")),
    db: Session = Depends(get_db),
):
    ticket_rows = db.query(
        Ticket.id,
        Ticket.category,
        Ticket.status,
        Ticket.priority,
        Ticket.department_id,
        Ticket.created_at,
        Ticket.updated_at,
    ).all()
    departments = db.query(Department.category, Department.name).all()
    rerouted_ticket_ids = {
        ticket_id
        for (ticket_id,) in db.query(TicketHistory.ticket_id).filter(
            TicketHistory.event_type == "rerouted"
        ).all()
    }

    counts = {}
    now = datetime.now(timezone.utc)
    stale_open = 0
    urgent_open = 0
    for row in ticket_rows:
        category = row.category or "Не определена"
        bucket = counts.setdefault(category, {
            "tickets": 0,
            "open": 0,
            "resolved": 0,
            "high_or_urgent_open": 0,
            "stale_open_72h": 0,
            "reroutes": 0,
        })
        bucket["tickets"] += 1
        is_open = row.status != "resolved"
        if is_open:
            bucket["open"] += 1
            if row.priority in {"high", "urgent"}:
                bucket["high_or_urgent_open"] += 1
                urgent_open += 1
            updated_at = row.updated_at or row.created_at
            if updated_at:
                if updated_at.tzinfo is None:
                    updated_at = updated_at.replace(tzinfo=timezone.utc)
                if (now - updated_at).total_seconds() >= 72 * 3600:
                    bucket["stale_open_72h"] += 1
                    stale_open += 1
        else:
            bucket["resolved"] += 1
        if row.id in rerouted_ticket_ids:
            bucket["reroutes"] += 1

    department_context = [
        {
            "category": category,
            "department": name,
            **counts.get(category, {
                "tickets": 0,
                "open": 0,
                "resolved": 0,
                "high_or_urgent_open": 0,
                "stale_open_72h": 0,
                "reroutes": 0,
            }),
        }
        for category, name in departments
    ]
    context = {
        "total_tickets": len(ticket_rows),
        "open_tickets": sum(item["open"] for item in counts.values()),
        "resolved_tickets": sum(item["resolved"] for item in counts.values()),
        "high_or_urgent_open": urgent_open,
        "stale_open_72h": stale_open,
        "departments": department_context,
        "category_totals": counts,
        "department_responsibilities": {
            "IT": (
                "рабочие компьютеры и периферия, программы, сеть, почта, доступы "
                "и оборудование аудиторий"
            ),
            "АХО": "помещения, мебель, освещение, сантехника и хозяйственное обслуживание",
            "Кадры": "кадровые документы, отпуска и справки",
            "Бухгалтерия": "расчёты, выплаты и бухгалтерские документы",
            "Учебный отдел": "расписание, ведомости и учебные обращения",
        },
    }
    try:
        answer = generate_manager_answer(data.question, context)
    except ManagerLLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"answer": answer, "model": settings.manager_llm_model, "provider": "ollama-local"}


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
def executors(
    user: User = Depends(require_roles("manager", "executor")),
    db: Session = Depends(get_db),
):
    workers = [user] if user.role == "executor" else (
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
