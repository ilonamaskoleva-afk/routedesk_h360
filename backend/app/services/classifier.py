import hashlib
from typing import Any

from backend.app.core.config import settings

CATEGORIES = ["IT", "АХО", "Кадры", "Бухгалтерия", "Учебный отдел"]
DEPARTMENTS = {
    "IT": "IT-отдел",
    "АХО": "Административно-хозяйственный отдел",
    "Кадры": "Отдел кадров",
    "Бухгалтерия": "Бухгалтерия",
    "Учебный отдел": "Учебное управление",
}
KEYWORDS = {
    "IT": ["компьютер", "принтер", "интернет", "wi-fi", "вайфай", "пароль", "почта", "программа", "сеть", "ноутбук", "проектор"],
    "АХО": ["лампа", "убор", "мебель", "дверь", "вода", "отоплен", "розетка", "кабинет", "ремонт", "батарея", "кран"],
    "Кадры": ["отпуск", "справка", "трудов", "приём", "кадров", "больничн", "увольнен", "оформлен"],
    "Бухгалтерия": ["зарплат", "начислен", "выплат", "командиров", "аванс", "налог", "бухгалтер", "расчёт", "расчет"],
    "Учебный отдел": ["оценк", "зачёт", "зачет", "экзамен", "ведомост", "расписан", "учебн", "студенческ", "дисциплин", "аудитор"],
}

class ClassifierError(RuntimeError):
    pass


def build_clarifying_questions(
    category: str,
    needs_review: bool,
    details: dict[str, str | None],
    already_clarified: bool = False,
) -> list[str]:
    questions = []
    object_name = details.get("object")
    location = details.get("location")

    if category in {"IT", "АХО"}:
        if not object_name:
            questions.append("Что именно не работает или требует обслуживания? Назовите устройство или объект.")
        elif object_name in {
            "принтер",
            "компьютер",
            "проектор",
            "освещение",
            "отопление",
            "дверь",
            "окно",
            "вода и сантехника",
        } and not location:
            questions.append("Где находится проблема? Укажите корпус, кабинет или аудиторию.")

    if needs_review and not questions and not already_clarified:
        questions.append("Уточните, что именно произошло и какой результат вы ожидаете.")

    return questions[:2]


def _baseline(text: str) -> dict[str, Any]:
    normalized = text.lower().replace("ё", "е")
    scores = {category: sum(word in normalized for word in words) for category, words in KEYWORDS.items()}
    category = max(scores, key=scores.get)
    confidence = min(0.95, 0.55 + 0.12 * scores[category]) if scores[category] else 0.0
    return {
        "category": category if scores[category] else "Не определена",
        "department": DEPARTMENTS[category] if scores[category] else "Требуется ручная маршрутизация",
        "confidence": confidence,
        "model_name": "keyword-baseline",
        "needs_review": confidence < 0.7,
    }


def classify_text(text: str, mode: str | None = None) -> dict[str, Any]:
    selected_mode = (mode or settings.classifier_mode).strip().lower()
    if selected_mode == "smart":
        try:
            from backend.app.services.smart_classifier import classify_smart
            result = classify_smart(text)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise ClassifierError(f"Transformer classifier could not be loaded: {exc}") from exc
    elif selected_mode == "baseline":
        result = _baseline(text)
    else:
        raise ClassifierError(f"Unsupported classifier mode: {selected_mode}")

    from backend.app.services.smart_classifier import extract_request_details

    details = extract_request_details(text)
    result.setdefault("object", details["object"])
    result.setdefault("location", details["location"])
    result["clarifying_questions"] = build_clarifying_questions(
        result["category"],
        result["needs_review"],
        {"object": result["object"], "location": result["location"]},
        already_clarified="уточнение заявителя:" in text.casefold(),
    )
    result["confidence"] = float(result["confidence"])
    result["needs_review"] = bool(result["needs_review"])
    result["text_hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return result
