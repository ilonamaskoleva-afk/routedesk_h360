import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from backend.app.routers import classification, tickets
from backend.app.schemas.dto import ClassifyIn, TicketCreate


class _FakeQuery:
    def __init__(self, result=None):
        self.result = result

    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def first(self):
        return self.result

    def all(self):
        return []


class _FakeDB:
    def __init__(self, department=None):
        self.added = []
        self.committed = False
        self.department = department

    def query(self, model):
        result = self.department if model is tickets.Department else None
        return _FakeQuery(result)

    def add(self, item):
        self.added.append(item)

    def flush(self):
        for item in self.added:
            if isinstance(item, tickets.Ticket) and not getattr(item, "id", None):
                item.id = 1

    def commit(self):
        self.committed = True

    def refresh(self, _item):
        return None

class NonActionableRequestTests(unittest.TestCase):
    def test_actionable_preview_is_not_persisted_before_ticket_creation(self):
        db = _FakeDB()
        prediction = {
            "category": "IT",
            "department": "Не направляется исполнителю",
            "department_id": None,
            "confidence": 0.9,
            "model_name": "test-model",
            "needs_review": False,
            "request_status": "actionable",
            "request_message": None,
            "clarifying_questions": [],
        }
        with patch.object(classification, "classify_text", return_value=prediction):
            classification.classify(
                ClassifyIn(text="Не работает принтер в кабинете 305"),
                user=SimpleNamespace(id=1),
                db=db,
            )

        self.assertEqual(db.added, [])
        self.assertFalse(db.committed)

    def test_preview_classification_does_not_persist_unsubmitted_text(self):
        db = _FakeDB()
        prediction = {
            "category": "IT",
            "department": "Не направляется исполнителю",
            "department_id": None,
            "confidence": 0.65,
            "model_name": "test-model",
            "needs_review": True,
            "request_status": "off_topic",
            "request_message": "Это не похоже на рабочую заявку.",
            "clarifying_questions": [],
        }
        with (
            patch.object(classification, "classify_text", return_value=prediction),
            patch.object(classification, "recommend_executor") as recommend,
        ):
            result = classification.classify(
                ClassifyIn(text="asdf qwer blorp"),
                user=SimpleNamespace(id=1),
                db=db,
            )

        self.assertEqual(result["request_status"], "off_topic")
        self.assertIsNone(result["category"])
        self.assertEqual(db.added, [])
        self.assertFalse(db.committed)
        recommend.assert_not_called()

    def test_ticket_endpoint_rejects_off_topic_text_before_writing(self):
        db = _FakeDB()
        prediction = {
            "category": "IT",
            "request_status": "off_topic",
            "request_message": "Это не похоже на рабочую заявку.",
        }
        with patch.object(tickets, "classify_text", return_value=prediction):
            with self.assertRaises(HTTPException) as raised:
                tickets.create_ticket(
                    TicketCreate(
                        description="asdf qwer blorp",
                        category="IT",
                        source="ai_classified",
                        use_ai=False,
                    ),
                    user=SimpleNamespace(id=1),
                    db=db,
                )

        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(raised.exception.detail["code"], "off_topic")
        self.assertEqual(db.added, [])
        self.assertFalse(db.committed)

    def test_uncertain_ticket_without_confirmed_category_uses_model_route(self):
        db = _FakeDB(SimpleNamespace(id=9, name="Отдел технической поддержки"))
        prediction = {
            "category": "IT",
            "request_status": "needs_clarification",
            "request_message": None,
            "confidence": 0.54,
            "text_hash": "hash",
            "model_name": "test-model",
        }
        with (
            patch.object(tickets, "classify_text", return_value=prediction),
            patch.object(tickets, "ticket_to_out", return_value={"id": 1}),
            patch.object(tickets, "recommend_executor", return_value=None),
        ):
            result = tickets.create_ticket(
                TicketCreate(
                    description="Нужна помощь с системой",
                    source="text_input",
                ),
                user=SimpleNamespace(id=1),
                db=db,
            )

        self.assertEqual(result, {"id": 1})
        created_ticket = next(item for item in db.added if isinstance(item, tickets.Ticket))
        self.assertEqual(created_ticket.category, "IT")
        self.assertEqual(created_ticket.department_id, 9)
        history = next(item for item in db.added if isinstance(item, tickets.TicketHistory))
        self.assertIn("предварительная категория AI", history.details)
        self.assertTrue(db.committed)

    def test_modified_quick_action_text_still_passes_the_off_topic_guard(self):
        db = _FakeDB()
        prediction = {
            "category": "IT",
            "request_status": "off_topic",
            "request_message": "Это не похоже на рабочую заявку.",
        }
        with patch.object(tickets, "classify_text", return_value=prediction):
            with self.assertRaises(HTTPException) as raised:
                tickets.create_ticket(
                    TicketCreate(
                        description="asdf qwer blorp",
                        category="IT",
                        source="quick_action_modified",
                        quick_action_id="printer_issue",
                        use_ai=False,
                    ),
                    user=SimpleNamespace(id=1),
                    db=db,
                )

        self.assertEqual(raised.exception.detail["code"], "off_topic")
        self.assertEqual(db.added, [])


if __name__ == "__main__":
    unittest.main()
