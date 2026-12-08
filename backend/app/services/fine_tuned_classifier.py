from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.core.config import settings
from backend.app.services.smart_classifier import _suggest_priority, extract_request_details


@lru_cache(maxsize=1)
def _load_classifier():
    model_path = Path(settings.finetuned_classifier_model_path)
    if not model_path.is_dir():
        raise FileNotFoundError(
            f"Fine-tuned model directory does not exist: {model_path}. "
            "Train the model first or set FINETUNED_CLASSIFIER_MODEL_PATH."
        )

    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        str(model_path),
        local_files_only=True,
    )
    device = torch.device(settings.transformer_device)
    model.to(device)
    model.eval()

    from backend.app.services.classifier import CATEGORIES

    id_to_label = {int(index): label for index, label in model.config.id2label.items()}
    if set(id_to_label.values()) != set(CATEGORIES):
        raise ValueError(
            "Fine-tuned model labels do not match the supported request categories."
        )
    labels = [id_to_label[index] for index in range(len(id_to_label))]
    return torch, tokenizer, model, device, labels


def prediction_from_probabilities(
    probabilities: list[float] | np.ndarray,
    labels: list[str],
    model_name: str,
) -> dict[str, Any]:
    scores = np.asarray(probabilities, dtype=np.float64)
    if scores.ndim != 1 or scores.size != len(labels) or not np.isfinite(scores).all():
        raise ValueError("Classifier returned invalid class probabilities.")
    if not labels or np.any(scores < 0) or scores.sum() <= 0:
        raise ValueError("Classifier returned invalid class probabilities.")

    scores = scores / scores.sum()
    ranked = np.argsort(scores)
    best_index = int(ranked[-1])
    confidence = float(scores[best_index])
    margin = confidence - (float(scores[ranked[-2]]) if len(ranked) > 1 else 0.0)
    category = labels[best_index]

    from backend.app.services.classifier import CATEGORIES, DEPARTMENTS

    if category not in CATEGORIES:
        raise ValueError("Classifier returned an unsupported category.")
    return {
        "category": category,
        "department": DEPARTMENTS[category],
        "confidence": confidence,
        "model_name": model_name,
        "needs_review": (
            confidence < settings.rubert_review_threshold
            or margin < settings.rubert_review_margin
        ),
        "score_margin": margin,
    }


def classify_finetuned(text: str) -> dict[str, Any]:
    torch, tokenizer, model, device, labels = _load_classifier()
    encoded = tokenizer(
        text,
        truncation=True,
        padding=True,
        max_length=128,
        return_tensors="pt",
    )
    encoded = {name: tensor.to(device) for name, tensor in encoded.items()}
    with torch.inference_mode():
        logits = model(**encoded).logits
        probabilities = torch.softmax(logits, dim=-1)[0].cpu().numpy()

    model_name = str(model.config._name_or_path or settings.finetuned_classifier_model_path)
    result = prediction_from_probabilities(probabilities, labels, model_name)
    result.update(extract_request_details(text))
    result["suggested_priority"] = _suggest_priority(text)
    return result
