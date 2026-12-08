import unittest
from unittest.mock import patch

import numpy as np

from backend.app.services.classifier import classify_text, service_type_for
from backend.app.services.fine_tuned_classifier import prediction_from_probabilities
from backend.app.services.manager_assistant import (
    MANAGER_INTENT_EXAMPLES,
    resolve_manager_intent,
)


class FineTunedClassifierTests(unittest.TestCase):
    def test_prediction_uses_saved_label_order_and_review_threshold(self):
        prediction = prediction_from_probabilities(
            [0.1, 0.8, 0.1],
            ["IT", "АХО", "Кадры"],
            "local-rubert",
        )

        self.assertEqual(prediction["category"], "АХО")
        self.assertEqual(prediction["model_name"], "local-rubert")
        self.assertFalse(prediction["needs_review"])

    def test_rubert_mode_is_opt_in_and_returns_clarification_status(self):
        with patch(
            "backend.app.services.fine_tuned_classifier.classify_finetuned",
            return_value={
                "category": "IT",
                "confidence": 0.51,
                "model_name": "local-rubert",
                "needs_review": True,
            },
        ):
            prediction = classify_text("Не работает система", mode="rubert")

        self.assertEqual(prediction["request_status"], "needs_clarification")
        self.assertEqual(prediction["service_type"], "ИТ-поддержка")

    def test_equipment_service_type_is_separate_from_routing_department(self):
        self.assertEqual(
            service_type_for("IT", "Не работает проектор в аудитории 305"),
            "Техническое обслуживание",
        )
        self.assertEqual(
            service_type_for("IT", "Не открывается рабочая почта"),
            "ИТ-поддержка",
        )


class ManagerIntentTests(unittest.TestCase):
    def test_it_department_question_is_recognized_without_embedding_fallback(self):
        with patch(
            "backend.app.services.manager_assistant.encode_texts",
            side_effect=AssertionError("the explicit department question should match directly"),
        ):
            resolved = resolve_manager_intent("Привет, расскажи про IT-отдел")

        self.assertEqual(resolved["intent"], "department")

    def test_semantic_intent_resolves_variation_and_rejects_unclear_query(self):
        week_examples = set(MANAGER_INTENT_EXAMPLES["week"])

        def fake_encode(texts):
            vectors = []
            for text in texts:
                if text == "Что произошло за эту неделю?":
                    vectors.append([1.0, 0.0])
                elif text in week_examples:
                    vectors.append([1.0, 0.0])
                else:
                    vectors.append([0.0, 1.0])
            return np.asarray(vectors, dtype=np.float32)

        with patch("backend.app.services.manager_assistant.encode_texts", side_effect=fake_encode):
            resolved = resolve_manager_intent("Что произошло за эту неделю?")
        self.assertEqual(resolved["intent"], "week")

        def unrelated_encode(texts):
            return np.asarray([[-1.0, 0.0]] + [[0.0, 1.0]] * (len(texts) - 1), dtype=np.float32)

        with patch("backend.app.services.manager_assistant.encode_texts", side_effect=unrelated_encode):
            unresolved = resolve_manager_intent("Какой сегодня курс валют?")
        self.assertIsNone(unresolved["intent"])


if __name__ == "__main__":
    unittest.main()
