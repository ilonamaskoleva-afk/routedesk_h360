import json
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from backend.app.routers import analytics
from backend.app.schemas.dto import ManagerAssistantQuestionIn
from backend.app.services.manager_llm import (
    ManagerLLMError,
    generate_manager_answer,
)


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *_args):
        return self

    def all(self):
        return self.rows


class _DB:
    def __init__(self, result_sets):
        self.result_sets = iter(result_sets)

    def query(self, *_columns):
        return _Query(next(self.result_sets))


class ManagerLLMTests(unittest.TestCase):
    def test_sends_only_context_to_local_ollama_and_returns_answer(self):
        context = {"total_tickets": 12, "departments": [{"category": "IT", "open": 3}]}
        response = BytesIO(
            json.dumps({"message": {"content": "ИТ-отдел ведёт 3 открытые заявки."}}).encode()
        )
        with (
            patch(
                "backend.app.services.manager_llm.settings.ollama_base_url",
                "http://127.0.0.1:11434",
            ),
            patch(
                "backend.app.services.manager_llm.settings.manager_llm_model",
                "qwen2.5:3b",
            ),
            patch(
                "backend.app.services.manager_llm.urlopen",
                return_value=response,
            ) as urlopen,
        ):
            answer = generate_manager_answer("Расскажи про IT-отдел", context)

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(payload["model"], "qwen2.5:3b")
        self.assertIn("Расскажи про IT-отдел", payload["messages"][1]["content"])
        self.assertIn('"total_tickets": 12', payload["messages"][1]["content"])
        self.assertEqual(answer, "ИТ-отдел ведёт 3 открытые заявки.")

    def test_refuses_non_local_ollama_address(self):
        with (
            patch(
                "backend.app.services.manager_llm.settings.ollama_base_url",
                "https://example.com",
            ),
            patch("backend.app.services.manager_llm.urlopen") as urlopen,
        ):
            with self.assertRaises(ManagerLLMError):
                generate_manager_answer("Привет", {})

        urlopen.assert_not_called()

    def test_manager_chat_passes_only_aggregated_ticket_context(self):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = [
            SimpleNamespace(
                id=1,
                category="IT",
                status="new",
                priority="urgent",
                department_id=4,
                created_at=now - timedelta(days=4),
                updated_at=now - timedelta(days=4),
            ),
            SimpleNamespace(
                id=2,
                category="IT",
                status="resolved",
                priority="normal",
                department_id=4,
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(days=1),
            ),
        ]
        db = _DB([rows, [("IT", "IT-отдел")], [(1,)]])
        captured = {}

        def fake_answer(question, context):
            captured["question"] = question
            captured["context"] = context
            return "В IT открыта одна срочная заявка."

        with patch.object(analytics, "generate_manager_answer", side_effect=fake_answer):
            response = analytics.manager_assistant_chat(
                ManagerAssistantQuestionIn(question="Расскажи про IT-отдел"),
                _user=SimpleNamespace(role="manager"),
                db=db,
            )

        self.assertEqual(response["answer"], "В IT открыта одна срочная заявка.")
        it_metrics = captured["context"]["departments"][0]
        self.assertEqual(it_metrics["tickets"], 2)
        self.assertEqual(it_metrics["open"], 1)
        self.assertEqual(it_metrics["high_or_urgent_open"], 1)
        self.assertEqual(it_metrics["stale_open_72h"], 1)
        self.assertEqual(it_metrics["reroutes"], 1)
        self.assertNotIn("description", captured["context"])


if __name__ == "__main__":
    unittest.main()
