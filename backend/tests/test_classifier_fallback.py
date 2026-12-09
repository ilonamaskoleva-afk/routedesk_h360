import unittest
from unittest.mock import patch

from backend.app.services import classifier
from backend.app.services.classifier import (
    ClassifierError,
    classify_text_with_fallback,
)


class ClassifierFallbackTests(unittest.TestCase):
    def test_falls_back_to_baseline_when_model_unavailable(self):
        with patch.object(classifier, "_run_classifier", side_effect=ClassifierError("model down")):
            result = classify_text_with_fallback("Не работает принтер в кабинете 305", mode="smart")

        self.assertTrue(result.get("fallback"))
        self.assertIn("fallback", result["model_name"])
        self.assertEqual(result["category"], "IT")
        self.assertIn(result["request_status"], {"actionable", "needs_clarification"})
        self.assertIsNotNone(result.get("suggested_priority"))
        self.assertEqual(len(result["text_hash"]), 64)

    def test_unknown_mode_still_raises(self):
        with self.assertRaises(ClassifierError):
            classify_text_with_fallback("Не работает принтер в кабинете 305", mode="nonsense")

    def test_baseline_mode_does_not_set_fallback_flag(self):
        result = classify_text_with_fallback("Не работает принтер в кабинете 305", mode="baseline")

        self.assertFalse(result.get("fallback"))
        self.assertEqual(result["category"], "IT")
        self.assertEqual(result["model_name"], "keyword-baseline")


if __name__ == "__main__":
    unittest.main()
