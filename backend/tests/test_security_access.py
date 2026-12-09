import unittest
from types import SimpleNamespace

from fastapi import HTTPException

from backend.app.core.rate_limit import SlidingWindowRateLimiter
from backend.app.routers.tickets import ensure_ticket_access


def make_user(role, *, user_id=1, department_id=None):
    return SimpleNamespace(id=user_id, role=role, department_id=department_id)


def make_ticket(*, ticket_id=1, author_id=1, department_id=1):
    return SimpleNamespace(id=ticket_id, author_id=author_id, department_id=department_id)


class TicketAccessTests(unittest.TestCase):
    def test_employee_can_access_own_ticket(self):
        ensure_ticket_access(make_ticket(author_id=5), make_user("employee", user_id=5))

    def test_employee_cannot_access_foreign_ticket(self):
        with self.assertRaises(HTTPException) as ctx:
            ensure_ticket_access(make_ticket(author_id=5), make_user("employee", user_id=6))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_executor_can_access_own_department(self):
        ensure_ticket_access(
            make_ticket(department_id=3),
            make_user("executor", user_id=7, department_id=3),
        )

    def test_executor_cannot_access_other_department(self):
        with self.assertRaises(HTTPException) as ctx:
            ensure_ticket_access(
                make_ticket(department_id=3),
                make_user("executor", user_id=7, department_id=4),
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_manager_can_access_any_ticket(self):
        ensure_ticket_access(
            make_ticket(author_id=1, department_id=9),
            make_user("manager", user_id=99, department_id=None),
        )

    def test_executor_without_department_is_denied(self):
        with self.assertRaises(HTTPException) as ctx:
            ensure_ticket_access(
                make_ticket(department_id=3),
                make_user("executor", user_id=7, department_id=None),
            )
        self.assertEqual(ctx.exception.status_code, 403)


class RateLimiterTests(unittest.TestCase):
    def test_blocks_after_limit_and_resets(self):
        limiter = SlidingWindowRateLimiter(max_attempts=3, window_seconds=60)
        key = "ip:127.0.0.1"
        self.assertTrue(limiter.allow(key))
        self.assertTrue(limiter.allow(key))
        self.assertTrue(limiter.allow(key))
        self.assertFalse(limiter.allow(key))
        limiter.reset(key)
        self.assertTrue(limiter.allow(key))

    def test_keys_are_independent(self):
        limiter = SlidingWindowRateLimiter(max_attempts=1, window_seconds=60)
        self.assertTrue(limiter.allow("ip:1.1.1.1"))
        self.assertFalse(limiter.allow("ip:1.1.1.1"))
        self.assertTrue(limiter.allow("ip:2.2.2.2"))

    def test_zero_window_expires_immediately(self):
        limiter = SlidingWindowRateLimiter(max_attempts=1, window_seconds=0)
        key = "email:a@example.com"
        self.assertTrue(limiter.allow(key))
        self.assertTrue(limiter.allow(key))


if __name__ == "__main__":
    unittest.main()
