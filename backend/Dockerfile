# Backend «Определитель типа сайта» (FastAPI + LLM)
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Индекс PyPI можно переопределить при сборке (например, зеркалом, если pypi.org
# недоступен из контейнера). По умолчанию — официальный PyPI.
ARG PIP_INDEX_URL=https://pypi.org/simple

# Сначала зависимости — кэшируется отдельным слоем
COPY requirements.txt ./
RUN pip install --no-cache-dir --index-url "$PIP_INDEX_URL" -r requirements.txt

# Код проекта (секреты .env исключены через .dockerignore)
COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
