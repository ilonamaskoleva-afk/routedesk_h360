import re
from functools import lru_cache

import numpy as np

from backend.app.core.config import settings

CATEGORY_EXAMPLES = {
    "IT": [
        "Не работает принтер в кабинете 305",
        "Компьютер не включается после обновления",
        "Не могу подключиться к Wi-Fi в корпусе 2",
        "Забыл пароль от рабочей почты",
        "Нужен доступ к сетевой папке кафедры",
        "Проектор не показывает изображение в аудитории",
        "Сломалась клавиатура или мышь на рабочем месте",
        "Нужно установить программу на ноутбук",
        "Не работает сканер в деканате",
        "Пропал интернет на рабочем компьютере",
        "Не открывается корпоративный портал",
        "Нужно настроить VPN для удаленной работы",
        "Не работает телефон или локальная сеть",
        "Закончился тонер в принтере",
        "Не получается войти в электронную почту",
        "Компьютер работает очень медленно",
        "Не работает камера и микрофон для видеоконференции",
        "Нужна учетная запись для нового сотрудника",
    ],
    "АХО": [
        "В кабинете протекает батарея отопления",
        "Перегорела лампа в аудитории",
        "Нужно заменить сломанный стул",
        "Не работает смыв в туалете",
        "Холодно в кабинете, отопление не работает",
        "Дверь плохо закрывается в корпусе",
        "Нужно организовать уборку помещения",
        "Закончилась вода в кулере",
        "Сломалась ручка двери в аудитории",
        "На потолке появилась протечка",
        "Нет горячей воды в помещении",
        "Разбилось окно в кабинете",
        "Засорилась раковина",
        "Не работает розетка в аудитории",
        "Нужно вывезти старую мебель",
        "В кабинете не работает кондиционер",
        "Нужно заменить замок на двери",
        "Не убран снег у входа в корпус",
    ],
    "Кадры": [
        "Хочу оформить ежегодный отпуск",
        "Нужна справка с места работы",
        "Как получить электронный больничный",
        "Ошибка в трудовой книжке",
        "Нужно оформить увольнение",
        "Изменились персональные данные сотрудника",
        "Нужна копия трудового договора",
        "Как подать заявление на отпуск за свой счет",
        "Нужна справка о стаже работы",
        "Как оформить прием нового сотрудника",
        "Прошу предоставить график отпусков",
        "Не учли отпуск в кадровой системе",
        "Нужно оформить перевод на другую должность",
        "Вопрос о надбавке к заработной плате",
        "Нужно внести изменения в личное дело",
        "Справка для визы сотруднику",
        "Нужно оформить командировку",
        "Какие документы нужны для трудоустройства",
    ],
    "Бухгалтерия": [
        "Не пришла зарплата за текущий месяц",
        "Ошибка в расчетном листке",
        "Как оформить авансовый отчет",
        "Вопрос по удержанию НДФЛ",
        "Не возместили расходы на командировку",
        "Задержали выплату отпускных",
        "Нужна выписка по расчетам",
        "Какие реквизиты указать для оплаты",
        "Не начислили материальную помощь",
        "Зарплата меньше ожидаемой суммы",
        "В платежном поручении неправильные реквизиты",
        "Нужен акт сверки расчетов",
        "Не оплатили счет поставщика",
        "Прошу уточнить начисление стипендии",
        "Ошибка в сумме компенсации",
        "Нужна справка о доходах",
        "Не возместили стоимость проезда",
        "Как получить закрывающие документы по закупке",
    ],
    "Учебный отдел": [
        "Не отображается оценка в ведомости",
        "Ошибка в расписании занятий",
        "Как подать заявление на пересдачу экзамена",
        "Студента ошибочно отчислили",
        "Нужна академическая справка",
        "Не работает личный кабинет студента",
        "Как изменить форму обучения",
        "Ведомость не подписана преподавателем",
        "Нужен дубликат диплома",
        "Как перевестись из другого вуза",
        "Не отображаются баллы за дисциплину",
        "Ошибка в теме курсовой работы",
        "Когда нужно сдать выпускную квалификационную работу",
        "Не могу записаться на дисциплину",
        "Нужно восстановить студенческий билет",
        "Пересдача не появилась в расписании",
        "Как оформить академический отпуск студенту",
        "Нужна справка об обучении",
    ],
}

DEPARTMENTS = {
    "IT": "IT-отдел",
    "АХО": "Административно-хозяйственный отдел",
    "Кадры": "Отдел кадров",
    "Бухгалтерия": "Бухгалтерия",
    "Учебный отдел": "Учебное управление",
}

OBJECT_TERMS = {
    "принтер": ("принтер", "картридж", "тонер"),
    "компьютер": ("компьютер", "ноутбук", "монитор", "клавиатура", "мышь"),
    "сеть": ("wi-fi", "вайфай", "интернет", "роутер", "сеть"),
    "почта": ("почта", "почтовый ящик", "email", "электронная почта"),
    "проектор": ("проектор",),
    "освещение": ("лампа", "светильник", "освещение"),
    "отопление": ("батарея", "радиатор", "отопление"),
    "дверь": ("дверь", "замок", "ручка двери"),
    "окно": ("окно", "стекло"),
    "вода и сантехника": ("кран", "раковина", "туалет", "вода", "труба"),
    "зарплата": ("зарплата", "заработная плата", "расчетный листок"),
    "отпуск": ("отпуск", "отпускные"),
    "расписание": ("расписание",),
    "оценка и ведомость": ("оценка", "ведомость", "баллы"),
    "студенческие документы": ("студенческий билет", "диплом", "академическая справка"),
}

LOCATION_PATTERN = re.compile(
    r"\b(?:кабинет(?:е|а)?|аудитор(?:ия|ии|ию)|корпус(?:е|а)?|"
    r"этаж(?:е|а)?|общежит(?:ие|ии))\s*(?:№|номер)?\s*[0-9a-zа-я/-]+",
    re.IGNORECASE,
)
GENERIC_REQUEST_PATTERN = re.compile(
    r"\b(?:помогите|помощь|вопрос|обращение|проблема|ситуация|"
    r"не понимаю|не знаю куда обратиться|оформление заявления)\b",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _load_encoder():
    import torch
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(settings.transformer_model_name)
    model = AutoModel.from_pretrained(settings.transformer_model_name)
    device = torch.device(settings.transformer_device)
    model.to(device)
    model.eval()
    return torch, tokenizer, model, device


def _encode(texts: list[str]) -> np.ndarray:
    torch, tokenizer, model, device = _load_encoder()
    encoded = tokenizer(
        texts,
        padding=True,
        truncation=True,
        max_length=128,
        return_tensors="pt",
    )
    encoded = {name: tensor.to(device) for name, tensor in encoded.items()}
    with torch.inference_mode():
        token_embeddings = model(**encoded).last_hidden_state
        mask = encoded["attention_mask"].unsqueeze(-1).expand_as(token_embeddings).float()
        embeddings = (token_embeddings * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
        embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
    return embeddings.cpu().numpy()


def encode_texts(texts: list[str]) -> np.ndarray:
    return _encode(texts)


@lru_cache(maxsize=1)
def _category_embeddings() -> dict[str, np.ndarray]:
    categories = list(CATEGORY_EXAMPLES)
    examples = [text for category in categories for text in CATEGORY_EXAMPLES[category]]
    vectors = encode_texts(examples)
    embeddings = {}
    offset = 0
    for category in categories:
        count = len(CATEGORY_EXAMPLES[category])
        embeddings[category] = vectors[offset : offset + count]
        offset += count
    return embeddings


def _suggest_priority(text: str) -> str:
    normalized = text.lower().replace("ё", "е")
    if re.search(r"\b(авария|затопило|искрит|запах газа|пожар|угроза жизни)\b", normalized):
        return "urgent"
    if re.search(r"\b(срочно|немедленно|сегодня|протекает|до \d{1,2}[:.]\d{2})\b", normalized):
        return "high"
    if re.search(r"\b(не срочно|когда будет возможность|в течение месяца)\b", normalized):
        return "low"
    return "normal"


def _extract_object(text: str) -> str | None:
    normalized = text.lower().replace("ё", "е")
    for name, terms in OBJECT_TERMS.items():
        if any(term in normalized for term in terms):
            return name
    return None


def extract_request_details(text: str) -> dict[str, str | None]:
    location_match = LOCATION_PATTERN.search(text)
    return {
        "object": _extract_object(text),
        "location": location_match.group(0) if location_match else None,
    }


def classify_smart(text: str) -> dict:
    query = encode_texts([text])[0]
    similarities = {}
    for category, examples in _category_embeddings().items():
        scores = examples @ query
        nearest = np.sort(scores)[-3:]
        similarities[category] = float(nearest.mean())

    ranked = sorted(similarities.items(), key=lambda item: item[1], reverse=True)
    best_category, best_score = ranked[0]
    margin = best_score - ranked[1][1]
    confidence = float(np.clip((best_score + 1.0) / 2.0, 0.0, 1.0))
    has_subject = _extract_object(text) is not None
    needs_review = (
        best_score < 0.38
        or margin < 0.04
        or not has_subject and len(text.split()) < 6
        or bool(GENERIC_REQUEST_PATTERN.search(text)) and not has_subject
    )
    details = extract_request_details(text)

    return {
        "category": best_category,
        "department": DEPARTMENTS[best_category],
        "confidence": round(confidence, 3),
        "similarity_score": round(best_score, 3),
        "score_margin": round(margin, 3),
        "model_name": settings.transformer_model_name,
        "needs_review": needs_review,
        "suggested_priority": _suggest_priority(text),
        **details,
    }
