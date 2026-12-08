import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.app.services.classifier import build_clarifying_questions
from backend.app.services.dispatch import build_executor_scores, score_departments
from backend.app.services.problem_analytics import build_problem_insights
from backend.app.models.entities import Department, Ticket, User
from backend.app.routers.analytics import executors as list_executors


class _Query:
    def __init__(self, results):
        self.results = results

    def filter(self, *_conditions):
        return self

    def order_by(self, *_columns):
        return self

    def all(self):
        return self.results


class _ExecutorAnalyticsDB:
    def __init__(self, workers):
        self.workers = workers

    def query(self, model):
        if model is User:
            return _Query(self.workers)
        if model is Ticket:
            return _Query([])
        if model is Department:
            return _Query([SimpleNamespace(id=1, name="IT-отдел")])
        raise AssertionError(f"Unexpected query model: {model}")


class DispatchAnalyticsTests(unittest.TestCase):
    def test_executor_analytics_only_returns_the_signed_in_executor(self):
        executor = SimpleNamespace(
            id=5,
            full_name="Демо Исполнитель",
            role="executor",
            department_id=1,
        )
        db = _ExecutorAnalyticsDB([executor, SimpleNamespace(id=6)])

        result = list_executors(executor, db)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["executor_id"], executor.id)
        self.assertEqual(result[0]["department"], "IT-отдел")

    def test_manager_executor_analytics_includes_the_team(self):
        workers = [
            SimpleNamespace(id=5, full_name="Демо Алексей Ветров", department_id=1),
            SimpleNamespace(id=6, full_name="Демо Марина Ланская", department_id=1),
        ]
        manager = SimpleNamespace(role="manager")
        db = _ExecutorAnalyticsDB(workers)

        result = list_executors(manager, db)

        self.assertEqual({item["executor_id"] for item in result}, {5, 6})

    def test_executor_recommendation_prefers_lower_active_load(self):
        now = datetime.now(timezone.utc)
        executors = [
            SimpleNamespace(id=1, full_name="Исполнитель А", department_id=1),
            SimpleNamespace(id=2, full_name="Исполнитель Б", department_id=1),
        ]
        tickets = [
            SimpleNamespace(
                assignee_id=1,
                status="in_progress",
                created_at=now - timedelta(hours=2),
                resolved_at=None,
            ),
            SimpleNamespace(
                assignee_id=1,
                status="in_progress",
                created_at=now - timedelta(hours=1),
                resolved_at=None,
            ),
            SimpleNamespace(
                assignee_id=2,
                status="resolved",
                created_at=now - timedelta(hours=3),
                resolved_at=now - timedelta(hours=1),
            ),
        ]

        scores = build_executor_scores(executors, tickets, now)

        self.assertEqual(scores[0]["executor_id"], 2)
        self.assertEqual(scores[0]["active_tickets"], 0)
        self.assertEqual(scores[0]["completed_last_30_days"], 1)
        self.assertEqual(scores[0]["resolution_sample_size_30d"], 1)
        self.assertIsNone(scores[0]["score"])

    def test_executor_score_is_not_claimed_without_comparison_history(self):
        executor = SimpleNamespace(id=1, full_name="Исполнитель", department_id=1)
        result = build_executor_scores([executor], [])[0]

        self.assertIsNone(result["score"])
        self.assertEqual(result["comparison_count"], 0)

    def test_executor_without_history_is_ranked_by_current_load(self):
        now = datetime.now(timezone.utc)
        busy_executor = SimpleNamespace(id=1, full_name="Исполнитель А", department_id=1)
        free_executor = SimpleNamespace(id=2, full_name="Исполнитель Б", department_id=1)
        tickets = [
            SimpleNamespace(
                assignee_id=1,
                status="in_progress",
                created_at=now - timedelta(hours=2),
                resolved_at=None,
            ),
        ]

        scores = build_executor_scores([busy_executor, free_executor], tickets, now)

        self.assertEqual(scores[0]["executor_id"], free_executor.id)
        self.assertIsNone(scores[0]["score"])
        self.assertEqual(scores[0]["score_basis"]["load"], 100)

    def test_clarifying_questions_ask_for_missing_object_or_location(self):
        self.assertEqual(
            build_clarifying_questions("IT", False, {"object": None, "location": None}),
            ["Что именно не работает или требует обслуживания? Назовите устройство или объект."],
        )
        self.assertEqual(
            build_clarifying_questions("IT", False, {"object": "проектор", "location": None}),
            ["Где находится проблема? Укажите корпус, кабинет или аудиторию."],
        )

    def test_low_confidence_without_missing_fields_gets_a_follow_up(self):
        questions = build_clarifying_questions(
            "Кадры",
            True,
            {"object": "отпуск", "location": None},
        )

        self.assertEqual(len(questions), 1)
        self.assertIn("какой результат", questions[0])

    def test_low_confidence_does_not_repeat_generic_question_after_answer(self):
        questions = build_clarifying_questions(
            "Кадры",
            True,
            {"object": "отпуск", "location": None},
            already_clarified=True,
        )

        self.assertEqual(questions, [])

    def test_department_score_uses_live_ticket_metrics(self):
        now = datetime.now(timezone.utc)
        department = SimpleNamespace(id=1, name="IT", category="IT")
        tickets = [
            SimpleNamespace(
                id=1,
                department_id=1,
                status="resolved",
                created_at=now - timedelta(hours=3),
                resolved_at=now - timedelta(hours=1),
            ),
            SimpleNamespace(
                id=2,
                department_id=1,
                status="new",
                created_at=now - timedelta(hours=2),
                resolved_at=None,
            ),
        ]
        histories = [
            SimpleNamespace(ticket_id=2, event_type="rerouted"),
        ]

        result = score_departments([department], tickets, histories, now)[0]

        self.assertEqual(result["tickets"], 2)
        self.assertEqual(result["open_tickets"], 1)
        self.assertEqual(result["completed_last_30_days"], 1)
        self.assertEqual(result["reroute_events"], 1)
        self.assertIsInstance(result["score"], int)

    def test_repeated_issue_groups_category_object_and_location(self):
        now = datetime.now(timezone.utc)
        tickets = [
            SimpleNamespace(
                id=1,
                category="IT",
                description="Не работает принтер в кабинете 305",
                department_id=1,
                status="new",
                created_at=now - timedelta(days=1),
            ),
            SimpleNamespace(
                id=2,
                category="IT",
                description="Принтер не работает в кабинете 305",
                department_id=1,
                status="resolved",
                created_at=now - timedelta(days=2),
            ),
        ]

        result = build_problem_insights(
            tickets,
            department_names={1: "IT-отдел"},
            rerouted_ticket_ids={1},
        )

        self.assertEqual(result["sample_size"], 2)
        self.assertEqual(len(result["repeated_issues"]), 1)
        self.assertEqual(result["repeated_issues"][0]["tickets"], 2)
        self.assertEqual(result["location_hotspots"][0]["location"], "кабинете 305")
        self.assertTrue(result["recommendations"])


if __name__ == "__main__":
    unittest.main()
