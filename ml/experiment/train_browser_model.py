import argparse
import base64
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

LABELS = ["IT", "АХО", "Кадры", "Бухгалтерия", "Учебный отдел"]
RANDOM_STATE = 42
MIN_RECOMMENDATION_CONFIDENCE = 0.35


def load_dataset(path: Path) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not {"text", "label"}.issubset(reader.fieldnames):
            raise ValueError("CSV должен содержать столбцы text,label")
        for line, row in enumerate(reader, start=2):
            text = (row.get("text") or "").strip()
            label = (row.get("label") or "").strip()
            if not text or label not in LABELS:
                raise ValueError(f"Некорректная запись CSV в строке {line}")
            texts.append(text)
            labels.append(label)

    counts = {label: labels.count(label) for label in LABELS}
    if len(texts) < 25 or any(count < 2 for count in counts.values()):
        raise ValueError(f"Недостаточно данных для обучения с разделением на выборки: {counts}")
    return texts, labels


def create_model() -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    analyzer="char",
                    ngram_range=(2, 5),
                    sublinear_tf=True,
                    max_features=12_000,
                ),
            ),
            (
                "classifier",
                LogisticRegression(max_iter=2_000, C=4.0, random_state=RANDOM_STATE),
            ),
        ]
    )


def encode_float32(values: np.ndarray) -> str:
    little_endian = np.asarray(values, dtype="<f4")
    return base64.b64encode(little_endian.tobytes()).decode("ascii")


def write_browser_model(model: Pipeline, path: Path) -> None:
    vectorizer = model.named_steps["tfidf"]
    classifier = model.named_steps["classifier"]
    features = vectorizer.get_feature_names_out().tolist()
    payload: dict[str, Any] = {
        "classes": classifier.classes_.tolist(),
        "features": features,
        "idf": encode_float32(vectorizer.idf_),
        "weights": encode_float32(classifier.coef_),
        "intercepts": encode_float32(classifier.intercept_),
        "minRecommendationConfidence": MIN_RECOMMENDATION_CONFIDENCE,
    }
    script = (
        "/* Generated from a labeled request CSV by "
        "ml/experiment/train_browser_model.py. */\n"
        "window.RouteDeskClassifierModel = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and export the offline RouteDesk browser classifier.")
    parser.add_argument("--data", required=True, type=Path, help="CSV file with text,label columns")
    parser.add_argument(
        "--model",
        type=Path,
        default=Path("routedesk-classifier-model.js"),
        help="Output JavaScript model loaded by the standalone HTML",
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=Path("ml/results/browser_classifier_metrics.json"),
        help="Output holdout evaluation report",
    )
    args = parser.parse_args()

    texts, labels = load_dataset(args.data)
    train_texts, test_texts, train_labels, test_labels = train_test_split(
        texts,
        labels,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=labels,
    )

    validation_model = create_model()
    validation_model.fit(train_texts, train_labels)
    probabilities = validation_model.predict_proba(test_texts)
    predictions = validation_model.classes_[probabilities.argmax(axis=1)]
    accepted = probabilities.max(axis=1) >= MIN_RECOMMENDATION_CONFIDENCE
    accepted_accuracy = (
        float(accuracy_score(np.asarray(test_labels)[accepted], predictions[accepted]))
        if accepted.any()
        else None
    )
    metrics = {
        "model": "Character TF-IDF + Logistic Regression",
        "training_rows": len(texts),
        "validation_rows": len(test_texts),
        "class_counts": {label: labels.count(label) for label in LABELS},
        "seed": RANDOM_STATE,
        "accuracy": float(accuracy_score(test_labels, predictions)),
        "macro_f1": float(f1_score(test_labels, predictions, average="macro")),
        "recommendation_threshold": MIN_RECOMMENDATION_CONFIDENCE,
        "recommendation_coverage": float(accepted.mean()),
        "accuracy_when_recommended": accepted_accuracy,
        "classification_report": classification_report(
            test_labels, predictions, labels=LABELS, zero_division=0, output_dict=True
        ),
        "warning": "Metrics are from a single stratified holdout split; real-world quality may differ.",
    }

    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    args.metrics.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    final_model = create_model()
    final_model.fit(texts, labels)
    write_browser_model(final_model, args.model)

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\nBrowser model saved to {args.model} ({args.model.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
