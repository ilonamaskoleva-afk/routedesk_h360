from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.app.models.entities import Department, Ticket, TicketHistory, User

MIN_RECENT_RESOLUTIONS_FOR_SCORE = 3


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def build_executor_scores(
    executors: list[User],
    tickets: list[Ticket],
    now: datetime | None = None,
) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    assigned: dict[int, list[Ticket]] = defaultdict(list)
    for ticket in tickets:
        if ticket.assignee_id is not None:
            assigned[ticket.assignee_id].append(ticket)

    raw = []
    for executor in executors:
        own_tickets = assigned[executor.id]
        active = [ticket for ticket in own_tickets if ticket.status != "resolved"]
        recently_resolved = [
            ticket for ticket in own_tickets
            if ticket.status == "resolved"
            and ticket.resolved_at is not None
            and _as_utc(ticket.resolved_at) >= cutoff
        ]
        durations = [
            (_as_utc(ticket.resolved_at) - _as_utc(ticket.created_at)).total_seconds() / 3600
            for ticket in own_tickets
            if ticket.status == "resolved"
            and ticket.resolved_at is not None
            and ticket.created_at is not None
            and _as_utc(ticket.resolved_at) >= cutoff
        ]
        raw.append({
            "executor_id": executor.id,
            "executor": executor.full_name,
            "department_id": executor.department_id,
            "assigned_tickets": len(own_tickets),
            "active_tickets": len(active),
            "completed_last_30_days": len(recently_resolved),
            "resolution_sample_size_30d": len(durations),
            "comparison_count": max(0, len(executors) - 1),
            "average_resolution_hours": sum(durations) / len(durations) if durations else None,
        })

    max_active = max((item["active_tickets"] for item in raw), default=0)
    max_completed = max((item["completed_last_30_days"] for item in raw), default=0)
    resolution_times = [
        item["average_resolution_hours"]
        for item in raw
        if item["average_resolution_hours"] is not None
    ]
    fastest_resolution = min(resolution_times, default=None)

    for item in raw:
        load_score = 100 * (1 - item["active_tickets"] / max_active) if max_active else 100
        completion_score = (
            100 * item["completed_last_30_days"] / max_completed if max_completed else 50
        )
        average = item["average_resolution_hours"]
        resolution_score = (
            min(100, 100 * fastest_resolution / average)
            if average and fastest_resolution is not None
            else 50
        )
        item["score"] = (
            round(0.5 * load_score + 0.3 * completion_score + 0.2 * resolution_score)
            if len(raw) > 1
            and item["resolution_sample_size_30d"] >= MIN_RECENT_RESOLUTIONS_FOR_SCORE
            else None
        )
        item["score_basis"] = {
            "load": round(load_score),
            "completed": round(completion_score),
            "resolution_time": round(resolution_score),
        }

    return sorted(
        raw,
        key=lambda item: (
            -(
                item["score"]
                if item["score"] is not None
                else round(0.5 * item["score_basis"]["load"] + 25)
            ),
            item["active_tickets"],
            item["executor"].casefold(),
        ),
    )


def recommend_executor(db: Session, department_id: int | None) -> dict | None:
    if department_id is None:
        return None
    executors = (
        db.query(User)
        .filter(User.role == "executor", User.department_id == department_id)
        .order_by(User.id)
        .all()
    )
    if not executors:
        return None
    executor_ids = [executor.id for executor in executors]
    tickets = db.query(Ticket).filter(Ticket.assignee_id.in_(executor_ids)).all()
    recommendation = build_executor_scores(executors, tickets)[0]
    if len(executors) == 1:
        recommendation["reason"] = (
            "В подразделении один исполнитель; сравнительный балл не рассчитывается."
        )
    elif recommendation["score"] is None:
        recommendation["reason"] = (
            "Недостаточно истории для оценки; рекомендация учитывает текущую нагрузку."
        )
    elif recommendation["assigned_tickets"]:
        recommendation["reason"] = (
            f"Сравнение с {recommendation['comparison_count']} исполнителями подразделения; "
            f"активных заявок: {recommendation['active_tickets']}; "
            f"закрыто за 30 дней: {recommendation['completed_last_30_days']}."
        )
    else:
        recommendation["reason"] = (
            f"Истории назначений пока нет; выбрано по текущей загрузке "
            f"({recommendation['active_tickets']} активных заявок)."
        )
    return recommendation


def score_departments(
    departments: list[Department],
    tickets: list[Ticket],
    histories: list[TicketHistory],
    now: datetime | None = None,
) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    by_department: dict[int, list[Ticket]] = defaultdict(list)
    ticket_department: dict[int, int] = {}
    for ticket in tickets:
        if ticket.department_id is not None:
            by_department[ticket.department_id].append(ticket)
            ticket_department[ticket.id] = ticket.department_id

    reroutes: dict[int, int] = defaultdict(int)
    for history in histories:
        department_id = ticket_department.get(history.ticket_id)
        if history.event_type == "rerouted" and department_id is not None:
            reroutes[department_id] += 1

    active_counts = [
        sum(ticket.status != "resolved" for ticket in by_department[department.id])
        for department in departments
    ]
    max_active = max(active_counts, default=0)
    average_times = []
    resolved_by_department = {}
    for department in departments:
        resolved = [
            ticket for ticket in by_department[department.id]
            if ticket.status == "resolved" and ticket.resolved_at is not None
        ]
        durations = [
            (ticket.resolved_at - ticket.created_at).total_seconds() / 3600
            for ticket in resolved
            if ticket.created_at is not None
        ]
        average = sum(durations) / len(durations) if durations else None
        if average is not None:
            average_times.append(average)
        completed_recently = sum(
            _as_utc(ticket.resolved_at) >= cutoff for ticket in resolved
        )
        resolved_by_department[department.id] = (average, completed_recently)
    fastest = min(average_times, default=None)

    results = []
    for department in departments:
        own_tickets = by_department[department.id]
        open_count = sum(ticket.status != "resolved" for ticket in own_tickets)
        average, completed_recently = resolved_by_department[department.id]
        reroute_count = reroutes[department.id]
        reroute_rate = reroute_count / len(own_tickets) if own_tickets else 0
        load_score = 100 * (1 - open_count / max_active) if max_active else 100
        resolution_score = (
            min(100, 100 * fastest / average)
            if average and fastest is not None
            else 50
        )
        routing_score = max(0, 100 * (1 - reroute_rate))
        score = round(0.4 * load_score + 0.35 * resolution_score + 0.25 * routing_score)
        results.append({
            "department_id": department.id,
            "department": department.name,
            "category": department.category,
            "tickets": len(own_tickets),
            "open_tickets": open_count,
            "resolved_tickets": len(own_tickets) - open_count,
            "completed_last_30_days": completed_recently,
            "reroute_events": reroute_count,
            "reroute_rate": round(reroute_rate, 3),
            "average_resolution_hours": round(average, 2) if average is not None else None,
            "score": score if own_tickets else None,
            "score_basis": {
                "load": round(load_score),
                "resolution_time": round(resolution_score),
                "routing": round(routing_score),
            },
        })
    return results
