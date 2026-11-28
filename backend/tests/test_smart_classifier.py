import unittest
from unittest.mock import patch

import numpy as np

from backend.app.services import smart_classifier


class SmartClassifierTests(unittest.TestCase):
    def test_selects_category_and_extracts_request_details(self):
        examples = {
            "IT": np.array([[0.0, 1.0], [0.0, 1.0], [0.0, 1.0]]),
            "АХО": np.array([[1.0, 0.0], [0.9, 0.1], [0.8, 0.2]]),
        }
        with (
            patch.object(smart_classifier, "_category_embeddings", return_value=examples),
            patch.object(smart_classifier, "_encode", return_value=np.array([[1.0, 0.0]])),
        ):
            result = smart_classifier.classify_smart(
                "В кабинете 305 срочно протекает батарея"
            )

        self.assertEqual(result["category"], "АХО")
        self.assertEqual(result["suggested_priority"], "high")
        self.assertEqual(result["object"], "отопление")
        self.assertEqual(result["location"], "кабинете 305")

    def test_ambiguous_similarities_require_manual_review(self):
        examples = {
            "IT": np.array([[1.0, 0.0], [1.0, 0.0], [1.0, 0.0]]),
            "АХО": np.array([[1.0, 0.0], [1.0, 0.0], [1.0, 0.0]]),
        }
        with (
            patch.object(smart_classifier, "_category_embeddings", return_value=examples),
            patch.object(smart_classifier, "_encode", return_value=np.array([[1.0, 0.0]])),
        ):
            result = smart_classifier.classify_smart("Помогите с заявкой")

        self.assertTrue(result["needs_review"])

    def test_generic_request_requires_clarification(self):
        examples = {
            "IT": np.array([[0.7, 0.7], [0.7, 0.7], [0.7, 0.7]]),
            "АХО": np.array([[0.7, 0.7], [0.7, 0.7], [0.7, 0.7]]),
        }
        with (
            patch.object(smart_classifier, "_category_embeddings", return_value=examples),
            patch.object(smart_classifier, "_encode", return_value=np.array([[1.0, 0.0]])),
        ):
            result = smart_classifier.classify_smart("Есть вопрос по оформлению заявления")

        self.assertTrue(result["needs_review"])


if __name__ == "__main__":
    unittest.main()
