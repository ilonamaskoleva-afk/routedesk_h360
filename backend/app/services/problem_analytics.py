import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from backend.app.models.entities import Ticket
from backend.app.services.smart_classifier import extract_request_details


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s/-]", " ", value.lower().replace("ё", "е"))).strip()


def build_problem_insights(
    tickets: list[Ticket],
    days: int = 90,
    department_names: dict[int, str] | None = None,
    rerouted_ticket_ids: set[int] | None = None,
) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    recent = [
        ticket for ticket in tickets
        if ticket.created_at is not None
        and _as_utc(ticket.created_at) >= cutoff
    ]
    groups: dict[tuple[str, str, str], list[Ticket]] = defaultdict(list)
    categories: dict[str, dict] = defaultdict(
        lambda: {"tickets": 0, "open_tickets": 0, "rerouted_tickets": 0}
    )
    locations: dict[str, dict] = defaultdict(
        lambda: {"tickets": 0, "open_tickets": 0, "categories": set()}
    )
    departments: dict[int, dict] = defaultdict(
        lambda: {"tickets": 0, "open_tickets": 0, "rerouted_tickets": 0}
    )

    for ticket in recent:
        details = extract_request_details(ticket.description)
        location = details["location"]
        location_key = _normalize(location) if location else ""
        issue_key = details["object"] or _normalize(ticket.description)
        groups[(ticket.category, issue_key, location_key)].append(ticket)

        category = categories[ticket.category]
        category["tickets"] += 1
        category["open_tickets"] += ticket.status != "resolved"
        category["rerouted_tickets"] += ticket.id in (rerouted_ticket_ids or set())

        if ticket.department_id is not None:
            department = departments[ticket.department_id]
            department["tickets"] += 1
            department["open_tickets"] += ticket.status != "resolved"
            department["rerouted_tickets"] += ticket.id in (rerouted_ticket_ids or set())

        if location:
            item = locations[location]
            item["tickets"] += 1
            item["open_tickets"] += ticket.status != "resolved"
            item["categories"].add(ticket.category)

    repeated = []
    for (category, issue, location), items in groups.items():
        if len(items) < 2:
            continue
        repeated.append({
            "category": category,
            "issue": issue,
            "location": location or None,
            "tickets": len(items),
            "open_tickets": sum(ticket.status != "resolved" for ticket in items),
        })
    repeated.sort(key=lambda item: (-item["tickets"], item["category"], item["issue"]))

    hotspots = [
        {"category": category, **values}
        for category, values in categories.items()
        if values["tickets"] >= 2
    ]
    hotspots.sort(key=lambda item: (-item["open_tickets"], -item["tickets"]))
    location_hotspots = [
        {
            "location": location,
            "tickets": values["tickets"],
            "open_tickets": values["open_tickets"],
            "categories": sorted(values["categories"]),
        }
        for location, values in locations.items()
        if values["tickets"] >= 2
    ]
    location_hotspots.sort(key=lambda item: (-item["tickets"], item["location"]))
    department_hotspots = [
        {
            "department_id": department_id,
            "department": (department_names or {}).get(department_id, str(department_id)),
            **values,
        }
        for department_id, values in departments.items()
        if values["tickets"] >= 2
    ]
    department_hotspots.sort(
        key=lambda item: (-item["open_tickets"], -item["tickets"], item["department"])
    )

    recommendations = []
    for issue in repeated[:5]:
        target = issue["location"] or issue["category"]
        recommendations.append({
            "scope": target,
            "category": issue["category"],
            "tickets": issue["tickets"],
            "action": (
                f"Проверить «{issue['issue']}» в зоне «{target}»: "
                f"за период поступило {issue['tickets']} похожих обращений."
            ),
        })
    for item in hotspots[:3]:
        if item["open_tickets"] >= 2:
            recommendations.append({
                "scope": item["category"],
                "category": item["category"],
                "tickets": item["tickets"],
                "action": (
                    f"Разобрать причины открытой очереди категории «{item['category']}» "
                    f"({item['open_tickets']} открытых из {item['tickets']})."
                ),
            })
    for item in department_hotspots[:3]:
        if item["open_tickets"] >= 2 or item["rerouted_tickets"] >= 2:
            recommendations.append({
                "scope": item["department"],
                "category": None,
                "tickets": item["tickets"],
                "action": (
                    f"Проверить процессы подразделения «{item['department']}»: "
                    f"{item['open_tickets']} открытых заявок и "
                    f"{item['rerouted_tickets']} заявок с перенаправлением."
                ),
            })

    return {
        "period_days": days,
        "sample_size": len(recent),
        "repeated_issues": repeated[:10],
        "category_hotspots": hotspots[:10],
        "location_hotspots": location_hotspots[:10],
        "department_hotspots": department_hotspots[:10],
        "recommendations": recommendations[:8],
    }
