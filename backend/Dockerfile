FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Предзагрузка модели классификатора в образ, чтобы не было холодного старта
# на первом запросе во время демонстрации.
ARG TRANSFORMER_MODEL_NAME=ai-forever/sbert_large_nlu_ru
ENV HF_HOME=/opt/hf-cache
RUN python -c "from transformers import AutoTokenizer, AutoModel; name='${TRANSFORMER_MODEL_NAME}'; AutoTokenizer.from_pretrained(name); AutoModel.from_pretrained(name)"

COPY alembic.ini /app/alembic.ini
COPY backend /app/backend
ENV PYTHONPATH=/app
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
