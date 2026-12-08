# Local RuBERT training and inference

The backend's default `smart` classifier remains the SBERT example-matching model. The fine-tuned classifier is opt-in and loads only a locally saved model directory; it does not download weights during inference.

## Train

Prepare a UTF-8 CSV with `text,label` columns and at least six examples for each supported label: `IT`, `АХО`, `Кадры`, `Бухгалтерия`, and `Учебный отдел`. Remove personal and other sensitive information before training. The loader tolerates unquoted commas inside request text by treating the final CSV field as the label, and rejects missing text, unknown labels, and undersized classes without printing request text.

```powershell
py -3.13 -m pip install -r ml\requirements.txt
py -3.13 ml\experiment\train_rubert.py --data path\to\clean_requests.csv --output ml\models\rubert --validate-only
py -3.13 ml\experiment\train_rubert.py --data path\to\clean_requests.csv --output ml\models\rubert
```

Training downloads the open-source `DeepPavlov/rubert-base-cased` checkpoint unless it is already cached. The output directory contains the fine-tuned model, tokenizer, and held-out test metrics.

## Enable in the backend

Set `CLASSIFIER_MODE=rubert` and `FINETUNED_CLASSIFIER_MODEL_PATH` to the trained model directory. In Docker Compose, `ml\models\rubert` is mounted read-only at `/models/rubert`; rebuild or restart the API after training. Keep `CLASSIFIER_MODE=smart` until the held-out results have been reviewed. The RuBERT mode asks for manual confirmation when the top score or class margin is low; it does not treat an uncalibrated score as a probability.

The current request dataset must pass the script's validation before it can be used. The existing browser classifier and the backend RuBERT classifier are separate model artifacts and are not retrained together.

## Local manager assistant LLM

The manager chat can generate free-form Russian answers with a local Ollama model. Install Ollama, then download the model once:

```powershell
ollama pull qwen2.5:3b
```

The backend defaults to `http://127.0.0.1:11434` and `qwen2.5:3b`. Override these with `OLLAMA_BASE_URL`, `MANAGER_LLM_MODEL`, or `MANAGER_LLM_TIMEOUT_SECONDS` if needed. The assistant endpoint is manager-only and sends the model aggregate ticket counts by department and status; it does not send ticket descriptions, names, or other personal data. Keep Ollama bound to localhost.
