import json
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
import joblib

LABELS = ["IT", "АХО", "Кадры", "Бухгалтерия", "Учебный отдел"]
RANDOM_STATE = 42

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample_requests.csv"
OUT = ROOT / "results"
OUT.mkdir(parents=True, exist_ok=True)

def main():
    df = pd.read_csv(DATA).dropna(subset=["text", "label"])
    df["text"] = df["text"].astype(str)
    df["label"] = df["label"].astype(str)
    
    train, test = train_test_split(df, test_size=0.25, random_state=RANDOM_STATE, stratify=df.label)
    
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ("clf", LinearSVC())
    ])
    model.fit(train.text, train.label)
    pred = model.predict(test.text)
    
    metrics = {
        "model": "TF-IDF + LinearSVC baseline",
        "test_rows": int(len(test)),
        "accuracy": float(accuracy_score(test.label, pred)),
        "macro_f1": float(f1_score(test.label, pred, average="macro", labels=LABELS, zero_division=0)),
        "labels": LABELS,
        "warning": "Synthetic demo dataset only. These metrics are not evidence of real-world model quality."
    }
    
    (OUT / "baseline_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    report = classification_report(test.label, pred, labels=LABELS, zero_division=0)
    (OUT / "baseline_report.txt").write_text(report, encoding="utf-8")
    cm = confusion_matrix(test.label, pred, labels=LABELS)
    pd.DataFrame(cm, index=LABELS, columns=LABELS).to_csv(OUT / "confusion_matrix.csv", encoding="utf-8-sig")
    joblib.dump(model, ROOT / "models" / "baseline.joblib")
    
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"\nSaved metrics and confusion matrix to {OUT}")

if __name__ == "__main__":
    (ROOT / "models").mkdir(exist_ok=True)
    main()
