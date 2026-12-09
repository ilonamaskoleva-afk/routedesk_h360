import hashlib
from typing import Any

from backend.app.core.config import settings

CATEGORIES = ["IT", "АХО", "Кадры", "Бухгалтерия", "Учебный отдел"]
NON_ACTIONABLE_SIMILARITY_THRESHOLD = 0.36
NON_ACTIONABLE_MARGIN_THRESHOLD = 0.05
NON_ACTIONABLE_MESSAGE = (
    "Сообщение слишком короткое или не содержит описания запроса. Оно не будет "
    "отправлено исполнителю и не попадёт в рабочие показатели. Опишите, что нужно "
    "сделать или что не работает."
)
REQUEST_CUES = (
    "нужн",
    "сроч",
    "прошу",
    "помог",
    "оборудован",
    "устройств",
    "проблем",
    "не работ",
    "слом",
    "ремонт",
    "заявк",
    "обращен",
    "акт",
    "аудитор",
    "зал",
    "кабинет",
    "корпус",
    "общежит",
    "оформ",
    "справк",
    "отпуск",
)
DEPARTMENTS = {
    "IT": "IT-отдел",
    "АХО": "Административно-хозяйственный отдел",
    "Кадры": "Отдел кадров",
    "Бухгалтерия": "Бухгалтерия",
    "Учебный отдел": "Учебное управление",
}
KEYWORDS = {
    "IT": ["оборудован", "актовый зал", "компьютер", "принтер", "интернет", "wi-fi", "вайфай", "пароль", "почта", "программа", "сеть", "ноутбук", "проектор"],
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


def service_type_for(category: str | None, text: str) -> str | None:
    if category != "IT":
        return category

    normalized = text.lower().replace("ё", "е")
    maintenance_terms = (
        "оборудован",
        "актовый зал",
        "проектор",
        "интерактивная доска",
        "микрофон",
        "акустическая система",
        "колонки",
        "hdmi",
    )
    if any(term in normalized for term in maintenance_terms):
        return "Техническое обслуживание"
    return "ИТ-поддержка"


def _has_request_cue(text: str) -> bool:
    normalized = text.casefold().replace("ё", "е")
    if any(cue in normalized for cue in REQUEST_CUES):
        return True
    return any(
        keyword in normalized
        for keywords in KEYWORDS.values()
        for keyword in keywords
    )


def _run_classifier(text: str, selected_mode: str) -> dict[str, Any]:
    if selected_mode == "smart":
        try:
            from backend.app.services.smart_classifier import classify_smart
            return classify_smart(text)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise ClassifierError(f"Transformer classifier could not be loaded: {exc}") from exc
    if selected_mode == "rubert":
        try:
            from backend.app.services.fine_tuned_classifier import classify_finetuned
            return classify_finetuned(text)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            raise ClassifierError(f"Fine-tuned RuBERT classifier could not be loaded: {exc}") from exc
    if selected_mode == "baseline":
        return _baseline(text)
    raise ClassifierError(f"Unsupported classifier mode: {selected_mode}")


def _finalize(result: dict[str, Any], text: str, selected_mode: str) -> dict[str, Any]:
    from backend.app.services.smart_classifier import extract_request_details

    details = extract_request_details(text)
    result.setdefault("object", details["object"])
    result.setdefault("location", details["location"])
    result["service_type"] = service_type_for(result.get("category"), text)
    if not result.get("suggested_priority"):
        try:
            from backend.app.services.smart_classifier import _suggest_priority
            result["suggested_priority"] = _suggest_priority(text)
        except (ImportError, OSError, RuntimeError, ValueError):
            result["suggested_priority"] = "normal"
    similarity = result.get("similarity_score")
    margin = result.get("score_margin")
    # The SBERT similarity and margin are only meaningful for the smart classifier.
    alphanumeric_count = sum(character.isalnum() for character in text)
    is_non_actionable = alphanumeric_count < 3 or (
        selected_mode == "smart"
        and similarity is not None
        and margin is not None
        and similarity < NON_ACTIONABLE_SIMILARITY_THRESHOLD
        and margin < NON_ACTIONABLE_MARGIN_THRESHOLD
        and not _has_request_cue(text)
    )
    result["request_status"] = (
        "off_topic"
        if is_non_actionable
        else "needs_clarification"
        if result["needs_review"]
        else "actionable"
    )
    result["request_message"] = NON_ACTIONABLE_MESSAGE if is_non_actionable else None
    result["clarifying_questions"] = [] if is_non_actionable else build_clarifying_questions(
        result["category"],
        result["needs_review"],
        {"object": result["object"], "location": result["location"]},
        already_clarified="уточнение заявителя:" in text.casefold(),
    )
    result["confidence"] = float(result["confidence"])
    result["needs_review"] = bool(result["needs_review"])
    result["text_hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return result


def classify_text(text: str, mode: str | None = None) -> dict[str, Any]:
    selected_mode = (mode or settings.classifier_mode).strip().lower()
    return _finalize(_run_classifier(text, selected_mode), text, selected_mode)


def classify_text_with_fallback(text: str, mode: str | None = None) -> dict[str, Any]:
    """Классифицирует текст; при недоступности модели откатывается на keyword-baseline.

    Создание заявки и предпросмотр классификации не должны падать из-за проблем с моделью.
    """
    selected_mode = (mode or settings.classifier_mode).strip().lower()
    if selected_mode in {"smart", "rubert"}:
        try:
            result = _run_classifier(text, selected_mode)
        except ClassifierError:
            result = _baseline(text)
            result["fallback"] = True
            result["model_name"] = f"{result['model_name']} (fallback)"
        return _finalize(result, text, selected_mode)
    return classify_text(text, selected_mode)
