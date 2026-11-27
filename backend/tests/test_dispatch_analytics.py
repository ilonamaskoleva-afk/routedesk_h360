import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.app.services.dispatch import build_executor_scores, score_departments
from backend.app.services.problem_analytics import build_problem_insights


class DispatchAnalyticsTests(unittest.TestCase):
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

    def test_executor_score_is_not_claimed_without_comparison_history(self):
        executor = SimpleNamespace(id=1, full_name="Исполнитель", department_id=1)
        result = build_executor_scores([executor], [])[0]

        self.assertIsNone(result["score"])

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
