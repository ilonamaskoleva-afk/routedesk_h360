import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from backend.app.core.config import settings


class ManagerLLMError(RuntimeError):
    pass


def generate_manager_answer(question: str, context: dict) -> str:
    base_url = settings.ollama_base_url.rstrip("/")
    parsed_url = urlparse(base_url)
    if parsed_url.scheme != "http" or parsed_url.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ManagerLLMError("Ollama must use a local HTTP address.")

    payload = {
        "model": settings.manager_llm_model,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Ты локальный ИИ-помощник руководителя RouteDesk. Отвечай по-русски, "
                    "кратко и по существу. Используй только переданный агрегированный "
                    "контекст; не выдумывай числа, сотрудников и обстоятельства. "
                    "Если данных недостаточно, прямо скажи об этом. Контекст не содержит "
                    "текстов заявок или персональных данных."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Вопрос руководителя: {question}\n\n"
                    "Агрегированные данные RouteDesk:\n"
                    f"{json.dumps(context, ensure_ascii=False)}"
                ),
            },
        ],
        "options": {"temperature": 0.2},
    }
    request = Request(
        f"{base_url}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=settings.manager_llm_timeout_seconds) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise ManagerLLMError(
            f"Ollama ответил HTTP {exc.code}: {detail or exc.reason}. "
            f"Проверьте, что загружена модель {settings.manager_llm_model}."
        ) from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ManagerLLMError(
            "Локальный Ollama не отвечает. Запустите Ollama и загрузите модель "
            f"командой `ollama pull {settings.manager_llm_model}`. Детали: {exc}"
        ) from exc

    answer = result.get("message", {}).get("content", "").strip()
    if not answer:
        raise ManagerLLMError("Ollama returned an empty answer.")
    return answer
