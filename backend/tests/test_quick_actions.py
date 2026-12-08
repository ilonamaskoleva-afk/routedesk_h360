import unittest

from backend.app.services.classifier import CATEGORIES
from backend.app.services.quick_actions import get_quick_action, get_quick_actions_config


class QuickActionConfigTests(unittest.TestCase):
    def test_quick_actions_use_categories_supported_by_the_ticket_backend(self):
        config = get_quick_actions_config()
        action_ids = [action["id"] for action in config["actions"]]

        self.assertEqual(len(action_ids), len(set(action_ids)))
        for action in config["actions"]:
            if action["category"] is not None:
                self.assertIn(action["category"], CATEGORIES)

    def test_prefilled_actions_define_inputs_for_every_required_field(self):
        for action in get_quick_actions_config()["actions"]:
            if action["ai_override"]:
                continue
            required_fields = action["template"]["required_fields"]
            self.assertTrue(required_fields)
            for field in required_fields:
                self.assertIn(field, action["dictionaries"])

    def test_other_action_keeps_category_unassigned_for_ai_classification(self):
        action = get_quick_action("other")

        self.assertIsNotNone(action)
        self.assertTrue(action["ai_override"])
        self.assertIsNone(action["category"])

    def test_unknown_action_is_not_returned(self):
        self.assertIsNone(get_quick_action("not-a-real-action"))


if __name__ == "__main__":
    unittest.main()
