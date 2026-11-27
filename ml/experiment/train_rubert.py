import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix

LABELS = ["IT", "АХО", "Кадры", "Бухгалтерия", "Учебный отдел"]
MODEL_NAME = "DeepPavlov/rubert-base-cased"
RANDOM_STATE = 42

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    # Загрузка данных
    df = pd.read_csv(args.data).dropna(subset=["text", "label"])
    df["text"] = df["text"].astype(str)
    df["label"] = df["label"].astype(str)
    
    print(f"Загружено {len(df)} заявок")
    print(f"Распределение по классам:\n{df.label.value_counts()}")
    
    if set(df.label) - set(LABELS):
        raise ValueError(f"Неизвестные метки: {set(df.label) - set(LABELS)}")
    
    # Разделение на train/val/test
    train_df, temp_df = train_test_split(df, test_size=0.30, random_state=RANDOM_STATE, stratify=df.label)
    val_df, test_df = train_test_split(temp_df, test_size=0.50, random_state=RANDOM_STATE, stratify=temp_df.label)
    
    print(f"Train: {len(train_df)}, Val: {len(val_df)}, Test: {len(test_df)}")
    
    # Импорт transformers
    try:
        from datasets import Dataset
        from transformers import AutoTokenizer, AutoModelForSequenceClassification, TrainingArguments, Trainer
    except ImportError as e:
        print(f"Ошибка импорта: {e}")
        print("Установите: pip install transformers datasets torch")
        return
    
    # Подготовка данных
    label2id = {label: i for i, label in enumerate(LABELS)}
    id2label = {i: label for label, i in label2id.items()}
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    
    def convert(frame):
        return Dataset.from_pandas(pd.DataFrame({
            "text": frame.text.tolist(),
            "labels": [label2id[x] for x in frame.label]
        }), preserve_index=False)
    
    train_ds, val_ds, test_ds = map(convert, (train_df, val_df, test_df))
    
    def tokenize(batch):
        return tokenizer(batch["text"], truncation=True, padding="max_length", max_length=128)
    
    train_ds = train_ds.map(tokenize, batched=True)
    val_ds = val_ds.map(tokenize, batched=True)
    test_ds = test_ds.map(tokenize, batched=True)
    
    # Модель
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME, num_labels=len(LABELS), label2id=label2id, id2label=id2label
    )
    
    training_args = TrainingArguments(
        output_dir=args.output,
        learning_rate=2e-5,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        num_train_epochs=args.epochs,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_macro_f1",
        logging_steps=10,
        report_to="none",
        seed=RANDOM_STATE
    )
    
    def compute_metrics(eval_pred):
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=1)
        return {
            "accuracy": accuracy_score(labels, preds),
            "macro_f1": f1_score(labels, preds, average="macro", zero_division=0)
        }
    
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        compute_metrics=compute_metrics
    )
    
    print("Начинаем обучение...")
    trainer.train()
    
    # Сохранение
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(output))
    tokenizer.save_pretrained(str(output))
    
    # Тестирование
    predictions = trainer.predict(test_ds)
    y_true = predictions.label_ids
    y_pred = np.argmax(predictions.predictions, axis=1)
    
    report = classification_report(y_true, y_pred, labels=list(range(len(LABELS))),
                                   target_names=LABELS, zero_division=0)
    
    metrics = {
        "model": MODEL_NAME,
        "test_rows": int(len(test_df)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "labels": LABELS
    }
    
    (output / "test_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "test_report.txt").write_text(report, encoding="utf-8")
    pd.DataFrame(confusion_matrix(y_true, y_pred, labels=list(range(len(LABELS)))),
                 index=LABELS, columns=LABELS).to_csv(output / "confusion_matrix.csv", encoding="utf-8-sig")
    
    print("\n" + "="*50)
    print("МЕТРИКИ НА ТЕСТОВОЙ ВЫБОРКЕ:")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("\n" + report)

if __name__ == "__main__":
    main()
