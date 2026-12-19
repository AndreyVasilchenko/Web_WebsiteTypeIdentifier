# Отчёт: деплой Website Type Identifier на VPS

**Дата:** 2026-12-20
**Сервер:** VPS `194.36.177.199` (Ubuntu 24.04, Docker Engine 29.10.2, Docker Compose v5.8.1)
**Проект:** агент определения типа сайта (FastAPI + React + DeepSeek через Ollama Cloud)

## Итог

Сервис развёрнут и работает публично:

| Что | Адрес |
|---|---|
| Frontend | http://194.36.177.199:5173 |
| Backend (API + Swagger) | http://194.36.177.199:8000/docs |

Проверено: `/health` → `{"status":"ok"}`; страница фронтенда отдаётся (HTTP 200);
`POST /analyze-site` через публичный адрес вернул HTTP 200 и корректный JSON
(5 шагов, итоговый тип сайта) за ~11 секунд.

## Параметры развёртывания

| Компонент | Детали |
|---|---|
| Каталог на сервере | `/opt/websitetypeidentifier` |
| `docker-compose.yml` | образы без сборки, сеть с фиксированным IP бэкенда `172.31.250.10` |
| `.env` | секреты LLM, права `600`; в образы не попадает |
| Образ backend | `andreyvvv/website-type-identifier-backend:latest` (публичный) |
| Digest backend | `sha256:1a5e7c8f3046ccb536cc68ce04d872b787efc699fac9689e59e508d0b0d77034` |
| Образ frontend | `andreyvvv/website-type-identifier-frontend:latest` (публичный) |
| Digest frontend | `sha256:45b0ba696a6f7eedcc4fd91be1895af3ffa76809e58080372da981caa837a269` |
| Контейнеры | `wti-backend` (`8000:8000`), `wti-frontend` (`5173:5173`), `--restart unless-stopped` |
| Логи | `docker compose logs -f backend|frontend` |

## Выполненные шаги

1. Проверены свободные порты 8000/5173 и отсутствие конфликта подсети
   `172.31.250.0/24` на сервере.
2. Создан каталог `/opt/websitetypeidentifier` (права 700).
3. Загружены `docker-compose.yml` и `.env` (права 600) по SSH.
4. Выполнены `docker compose pull` и `docker compose up -d`.
5. Проверены статусы контейнеров, health и полный сценарий анализа снаружи.

## Обновление версии

Локально:

```bash
docker compose build
docker push andreyvvv/website-type-identifier-backend:latest
docker push andreyvvv/website-type-identifier-frontend:latest
```

На сервере:

```bash
cd /opt/websitetypeidentifier
docker compose pull
docker compose up -d
```

## Примечания

- Секреты (ключ Ollama Cloud) хранятся только в `/opt/websitetypeidentifier/.env`
  (`600`) и локальном `.env`; в образы и репозиторий не попадают.
- Frontend запущен dev-сервером Vite (`npm run dev`), как требует ТЗ.
- Порт 8000 открыт наружу по требованию ТЗ (проброс порта backend).
- Firewall (UFW) на сервере не настраивался: Docker публикует порты в обход UFW.
- Для локальной сборки на этой машине использовалось зеркало PyPI
  (`PIP_INDEX_URL`), потому что pypi.org недоступен из контейнеров; на сервере
  образ уже собран, зеркало не используется.

## Обновление 2026-12-20: страницы без видимого текста

При проверке `https://www.reg.ru/` выяснилось, что сайт отдаёт антибот-заглушку
(200 OK, внутри только JS-проверка) — сервис возвращал ошибку «не осталось
текста». Добавлена обработка: если текста меньше `MIN_TEXT_CHARS` (80 знаков),
используются `title`/`description`, иначе возвращается HTTP 400 с понятным
объяснением. Образ backend пересобран и опубликован (digest `sha256:1a5e7c8f…`),
на сервере выполнен `redeploy.sh`; frontend не менялся.
Проверено: reg.ru → HTTP 400 с объяснением, example.com → HTTP 200 с анализом.
