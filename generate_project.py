from pathlib import Path
import shutil
import zipfile


SOURCE = Path(__file__).resolve().parent
PROJECT = SOURCE / "routedesk_backend_ml"
ARCHIVE = SOURCE / "routedesk_backend_ml.zip"
PROJECT_FILES = (
    "backend",
    "ml/experiment",
    "ml/data/sample_requests.csv",
    "ml/models/baseline.joblib",
    "ml/results",
    "docker-compose.yml",
    "api-integration.js",
    "routedesk-live-analytics.js",
    "routedesk-classifier-model.js",
    "routedesk_prototype (2).html",
)

README = """\
# RouteDesk — Backend + ML

The interactive prototype uses the trained browser classifier in
`routedesk-classifier-model.js`. The separate FastAPI backend can use the
Russian `ai-forever/sbert_large_nlu_ru` transformer
(`CLASSIFIER_MODE=smart`) or the keyword fallback (`CLASSIFIER_MODE=baseline`).
The transformer weights download on the first API classification and are
cached in a persistent Docker volume; inference runs locally on the configured
CPU. For an offline deployment, point `TRANSFORMER_MODEL_NAME` at a local copy
of the model directory. Request text is not sent to an external inference API.

Manager-only API analytics include department and executor workload scores,
recommended assignees for new tickets, manager-confirmed assignment, and
recurring issue groups based on category, extracted object, and location.
Scores are transparent heuristics from ticket history, not calibrated
probabilities; recurring-issue recommendations are prompts for human review.

Quick-action templates are loaded from `backend/app/data/quick_actions.json`.
Authenticated clients can list them at `/api/v1/quick-actions`, load a
template and its reference-field definitions at
`/api/v1/quick-actions/{action_id}`, and request locations or devices from
`/api/v1/references/locations` and `/api/v1/references/devices`. Empty
reference lists fall back to manual entry in the form. Quick-action ticket
metadata is stored with the ticket; its SLA value is informational and does
not yet trigger deadline monitoring or escalation.

Serve the prototype from this directory:

```bash
python -m http.server 5500
```

Then open `http://localhost:5500/routedesk_prototype%20(2).html`.

To start the API and database with Docker Compose:

```bash
docker compose up --build
```
"""


def main() -> None:
    PROJECT.mkdir(parents=True, exist_ok=True)
    for relative_path in PROJECT_FILES:
        source = SOURCE / relative_path
        destination = PROJECT / relative_path
        if source.is_dir():
            shutil.copytree(
                source,
                destination,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    (PROJECT / "README.md").write_text(README, encoding="utf-8")
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in PROJECT.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(PROJECT.parent))

    print(f"Project files generated in {PROJECT}")
    print(f"Archive generated at {ARCHIVE}")


if __name__ == "__main__":
    main()
