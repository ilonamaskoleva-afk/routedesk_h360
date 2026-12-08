import unittest
from unittest.mock import patch

from backend.app.services.classifier import classify_text


class ClassifierStatusTests(unittest.TestCase):
    def test_low_similarity_and_margin_mark_text_off_topic(self):
        prediction = {
            "category": "IT",
            "confidence": 0.67,
            "model_name": "test-model",
            "needs_review": True,
            "similarity_score": 0.34,
            "score_margin": 0.03,
        }
        with patch(
            "backend.app.services.smart_classifier.classify_smart",
            return_value=prediction,
        ):
            result = classify_text("asdf qwer blorp", mode="smart")

        self.assertEqual(result["request_status"], "off_topic")
        self.assertEqual(result["clarifying_questions"], [])
        self.assertIn("не будет отправлено исполнителю", result["request_message"])

    def test_short_uncertain_text_requires_clarification_not_rejection(self):
        prediction = {
            "category": "IT",
            "confidence": 0.76,
            "model_name": "test-model",
            "needs_review": True,
            "similarity_score": 0.52,
            "score_margin": 0.043,
        }
        with patch(
            "backend.app.services.smart_classifier.classify_smart",
            return_value=prediction,
        ):
            result = classify_text("Помогите", mode="smart")

        self.assertEqual(result["request_status"], "needs_clarification")
        self.assertIsNone(result["request_message"])

    def test_uncertain_equipment_request_is_kept_for_routing(self):
        prediction = {
            "category": "IT",
            "confidence": 0.54,
            "model_name": "test-model",
            "needs_review": True,
            "similarity_score": 0.29,
            "score_margin": 0.02,
        }
        with patch(
            "backend.app.services.smart_classifier.classify_smart",
            return_value=prediction,
        ):
            result = classify_text(
                "срочно оборудование в актовый зал",
                mode="smart",
            )

        self.assertEqual(result["request_status"], "needs_clarification")
        self.assertEqual(result["category"], "IT")
        self.assertEqual(result["service_type"], "Техническое обслуживание")


if __name__ == "__main__":
    unittest.main()
