# Website Type Identifier

AI-агент, который определяет **тип сайта** (лендинг, блог, интернет-магазин,
маркетплейс, SaaS, форум, новостной портал и т.п.) по тексту страницы и
объясняет сделанный вывод.

Пользователь вставляет ссылку → backend скачивает HTML, очищает его от тегов,
просит LLM составить план анализа, выполняет каждый шаг отдельным запросом и
объединяет результаты в итоговый анализ. Frontend показывает план, промежуточные
результаты и итоговые карточки с анимацией.

**LLM:** DeepSeek 4.1-flash через Ollama Cloud (OpenAI-совместимый API
`https://ollama.com/v1`), модель `deepseek-v4.1-flash:1017`.

## Стек

| Часть | Технологии |
|---|---|
| Backend | Python 3.11+ (в контейнере — 3.11), FastAPI, Uvicorn, OpenAI SDK, httpx, BeautifulSoup4, python-dotenv |
| Frontend | React 18, Vite, TypeScript, Tailwind CSS, Framer Motion, Axios |
| Инфраструктура | Docker, Docker Compose, Ollama Cloud |

## Структура проекта

```
backend/
  app/
    main.py                  # FastAPI-приложение, CORS, /health
    routers/llm.py           # /chat, /chat-with-system, /chat-json, /analyze-site
    services/llm_client.py   # LLMClient для OpenAI-совместимого API
    services/analyzer.py     # скачивание, очистка HTML, цепочка анализа
  requirements.txt
  Dockerfile
frontend/
  src/App.tsx                # интерфейс: форма, лоадер, карточки результата
  src/components/            # Loader, ResultCard
  src/api.ts                 # Axios-клиент и обработка ошибок
  Dockerfile                 # multi-stage: node:22-alpine -> nginx:1.27-alpine
  nginx.conf                 # статика + прокси /analyze-site и /health
docker-compose.yml           # backend + frontend
.env.example                 # шаблон переменных окружения
```

## Быстрый старт (локально, без Docker)

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Откройте `http://localhost:5173`. Vite проксирует `/analyze-site` на
`http://localhost:8000` (переопределяется переменной `VITE_API_PROXY_TARGET`).

### Переменные окружения

Скопируйте `.env.example` в `.env` в корне проекта и заполните:

| Переменная | Назначение | По умолчанию |
|---|---|---|
| `BASE_URL` | OpenAI-совместимый endpoint | `https://ollama.com/v1` |
| `API_KEY` | ключ Ollama Cloud | — |
| `MODEL` | имя модели | `deepseek-v4.1-flash:1017` |
| `REASONING_EFFORT` | `none` отключает рассуждения | `none` |
| `MAX_TOKENS` | лимит ответа модели | `4096` |
| `REQUEST_TIMEOUT` | таймаут запроса к LLM, сек | `120` |
| `LLM_RETRY_ATTEMPTS` | число попыток при ошибках | `3` |
| `FETCH_TIMEOUT` | таймаут скачивания сайта, сек | `20` |
| `PAGE_TEXT_LIMIT` | максимум символов текста страницы | `15000` |
| `MIN_TEXT_CHARS` | минимум знаков для анализа (иначе JS-заглушка) | `80` |
| `ALLOW_PRIVATE_URLS` | разрешить localhost/приватные IP | `false` |
| `CORS_ORIGINS` | список origin через запятую или `*` | `*` |
| `LOG_LEVEL` | уровень логирования backend | `INFO` |
| `BACKEND_BIND` | адрес публикации backend (docker compose) | `127.0.0.1` |
| `BACKEND_PORT` | порт backend на хосте (compose) | `8000` |
| `FRONTEND_BIND` | адрес публикации frontend (compose) | `127.0.0.1` |
| `FRONTEND_PORT` | порт frontend на хосте (compose) | `5173` |
| `VITE_API_PROXY_TARGET` | цель прокси dev-сервера Vite (окружение или `frontend/.env`) | `http://localhost:8000` |
| `VITE_DEV_HOST` | адрес dev-сервера Vite (окружение или `frontend/.env`) | `127.0.0.1` |
| `PIP_INDEX_URL` | индекс PyPI при сборке образа | `https://pypi.org/simple` |

## Запуск в Docker

```bash
docker compose up -d --build
```

- Frontend: `http://localhost:5173` (production-сборка, nginx)
- Backend: только с localhost — `http://localhost:8000` (по умолчанию) или
  порт из `BACKEND_PORT` (локально в `.env` задан `8010`).
  Swagger: `http://localhost:8010/docs`.

Снаружи публикуется только nginx фронтенда; API доступен через него по пути
`/analyze-site`. Dev-сервер Vite в контейнер не входит и наружу не публикуется
(локально `npm run dev` слушает только `127.0.0.1`).

## API

### `POST /analyze-site`

```json
{ "url": "https://example.com" }
```

Ответ:

```json
{
  "url": "https://example.com",
  "steps": ["шаг 1", "шаг 2", "..."],
  "intermediate_results": [
    { "step": "шаг 1", "result": "вывод по шагу 1" }
  ],
  "final_analysis": {
    "type": "интернет-магазин",
    "reason": "почему выбран этот тип",
    "analysis": "краткий анализ",
    "conclusions": ["вывод 1", "вывод 2"],
    "examples": [{ "title": "пример", "description": "пояснение" }]
  }
}
```

Ошибки скачивания/парсинга → **HTTP 400**, ошибки LLM → **HTTP 502**.

### Прочие ручки

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/chat` | простой запрос: `{ "prompt": "..." }` |
| POST | `/chat-with-system` | `{ "system_prompt": "...", "user_prompt": "..." }` |
| POST | `/chat-json` | то же + необязательный `jsonStandard` |
| GET | `/health` | проверка живости |

Эти ручки доступны только с localhost (или изнутри Docker-сети); публично
проксируются только `/analyze-site` и `/health`.

## Особенности реализации

- **Безопасность.** Frontend собирается в production-режиме и раздаётся nginx;
  dev-сервер Vite никогда не публикуется наружу (инцидент 2026-12-20 описан в
  `DEPLOY_REPORT.md`). Backend не публикуется в интернет, наружу открыт только
  nginx. Vite обновлён до актуальной версии, `npm audit` чист.
- **SSRF-защита:** разрешены только `http/https` и публичные IP; запросы к
  localhost/приватным адресам блокируются (отключается `ALLOW_PRIVATE_URLS=true`).
- **Повторы:** LLM-запросы повторяются до 3 раз с задержкой; при невалидном JSON
  запрос повторяется. Если провайдер не поддерживает `response_format`, клиент
  автоматически повторяет запрос без него.
- **`reasoning_effort: none`** обязателен для DeepSeek-flash: иначе бюджет
  токенов уходит в рассуждения.
- Промежуточные результаты хранятся в памяти и возвращаются клиенту.

## Деплой

Сервис развёрнут на VPS: **http://194.36.177.199/**

Подробности — в `DEPLOY_REPORT.md`, история разработки — в
`ОПИСАНИЕ_ПРОЕКТА.md`.

## Ограничения

- SPA-сайты (React/Vue без SSR) скачиваются почти пустыми: GET не выполняет JS.
- Сайты с JS-проверкой и антибот-защитой (например, `reg.ru`) отдают страницу без
  видимого текста. Сервис распознаёт это, при наличии использует
  `title`/`description` из метаданных, иначе возвращает HTTP 400 с понятным
  объяснением. Headless-браузер не подключён: на текущем VPS (709 МБ RAM)
  Chromium не помещается.
- Анализ занимает 10–60 секунд в зависимости от числа шагов и скорости модели.
- Тип сайта определяет LLM по тексту — возможны ошибки на нестандартных страницах.
