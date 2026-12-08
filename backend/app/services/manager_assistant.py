import re
from functools import lru_cache

import numpy as np

from backend.app.services.smart_classifier import encode_texts


MANAGER_INTENT_EXAMPLES = {
    "week": [
        "Сколько заявок поступило и решено за последнюю неделю?",
        "Покажи недельную динамику обращений.",
        "Какие итоги работы за 7 дней?",
        "Сколько обращений создали на этой неделе?",
    ],
    "stalled": [
        "Какие заявки давно не обновлялись?",
        "Покажи обращения без движения больше трех дней.",
        "Где есть просроченные или зависшие заявки?",
        "Что долго ожидает ответа исполнителя?",
    ],
    "reroutes": [
        "В каких подразделениях больше всего перенаправлений?",
        "Как часто заявки отправляли не туда?",
        "Покажи статистику переадресации обращений.",
        "Куда чаще всего перенаправляют заявки?",
    ],
    "repeats": [
        "Какие проблемы повторяются чаще всего?",
        "Покажи повторяющиеся темы обращений.",
        "Есть ли повторные жалобы по одним и тем же помещениям?",
        "Какие причины заявок встречаются регулярно?",
    ],
    "load": [
        "Как распределена нагрузка между исполнителями?",
        "Кто из сотрудников сейчас сильнее всего загружен?",
        "Сколько активных заявок у каждого исполнителя?",
        "Какие заявки остались без назначения?",
    ],
    "urgent": [
        "Какие заявки требуют внимания в первую очередь?",
        "Покажи открытые обращения с высоким приоритетом.",
        "Есть ли срочные заявки без обновления?",
        "Что сейчас самое критичное в очереди?",
    ],
    "department": [
        "Расскажи про ИТ-отдел.",
        "Чем занимается отдел информационных технологий?",
        "Как работает техническая поддержка?",
        "Какие заявки обрабатывает IT-отдел?",
    ],
}

MIN_INTENT_SIMILARITY = 0.38
MIN_INTENT_MARGIN = 0.025


@lru_cache(maxsize=1)
def _intent_embeddings() -> dict[str, np.ndarray]:
    embeddings = {}
    examples = [
        example
        for intent in MANAGER_INTENT_EXAMPLES
        for example in MANAGER_INTENT_EXAMPLES[intent]
    ]
    vectors = encode_texts(examples)
    offset = 0
    for intent, intent_examples in MANAGER_INTENT_EXAMPLES.items():
        count = len(intent_examples)
        embeddings[intent] = vectors[offset : offset + count]
        offset += count
    return embeddings


def resolve_manager_intent(question: str) -> dict[str, str | float | None]:
    question = question.strip()
    if not question:
        raise ValueError("Question must not be empty.")

    normalized = question.casefold().replace("ё", "е")
    asks_about_it = re.search(
        r"(^|[^а-яa-z0-9])(?:ит|it)(?=$|[^а-яa-z0-9])|"
        r"информационн\w*\s+технолог|техническ\w*\s+поддержк",
        normalized,
    )
    asks_about_department = re.search(
        r"отдел|подраздел|команд|расскаж|чем занимается|что делает",
        normalized,
    )
    if asks_about_it and asks_about_department:
        return {"intent": "department", "similarity": 1.0, "margin": 1.0}

    query = encode_texts([question])[0]
    similarities = {}
    for intent, examples in _intent_embeddings().items():
        scores = examples @ query
        similarities[intent] = float(np.sort(scores)[-3:].mean())

    ranked = sorted(similarities.items(), key=lambda item: item[1], reverse=True)
    best_intent, best_score = ranked[0]
    margin = best_score - ranked[1][1]
    accepted = best_score >= MIN_INTENT_SIMILARITY and margin >= MIN_INTENT_MARGIN
    return {
        "intent": best_intent if accepted else None,
        "similarity": round(best_score, 4),
        "margin": round(margin, 4),
    }
