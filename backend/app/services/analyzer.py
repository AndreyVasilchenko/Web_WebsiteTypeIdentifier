"""Скачивание сайта, очистка HTML и многошаговый анализ через LLM.

Сценарий (по ТЗ):
1. скачать HTML по URL;
2. очистить HTML от тегов, оставив текст (BeautifulSoup);
3. получить у LLM план анализа (``chat_json``);
4. выполнить каждый шаг отдельным запросом (шаг — системный промпт,
   очищенный текст сайта — user_prompt);
5. финальным ``chat_json`` объединить промежуточные результаты.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import socket
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.services.llm_client import LLMClient, LLMError, get_llm_client

logger = logging.getLogger(__name__)

MAX_STEPS = 6
DEFAULT_PAGE_TEXT_LIMIT = 15000
DEFAULT_FETCH_TIMEOUT = 20.0
DEFAULT_MIN_TEXT_CHARS = 80

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0 Safari/537.36 "
        "WebsiteTypeIdentifier/1.0"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru,en;q=0.8",
}

# Теги, содержимое которых не является текстом страницы.
REMOVED_TAGS = ("script", "style", "noscript", "template", "svg", "canvas", "iframe")

PLANNER_SYSTEM_PROMPT = (
    "Ты бот-анализатор сайтов. По очищенному тексту страницы составь план анализа, "
    "который позволит определить тип сайта: лендинг, корпоративный сайт, блог, "
    "новостной портал, интернет-магазин, маркетплейс, SaaS-сервис, справочник, "
    "форум, образовательная платформа и т.п. План должен состоять из 3–5 шагов; "
    "каждый шаг — отдельная инструкция для аналитика: что именно проверить в тексте "
    "и какой вывод сделать."
)
PLANNER_USER_PROMPT = "Текст страницы:\n\n{text}\n\nСоставь план анализа сайта."
PLANNER_JSON_STANDARD = '{"steps": ["<шаг 1>", "<шаг 2>", "<шаг 3>"]}'

FINAL_SYSTEM_PROMPT = (
    "У тебя есть результаты промежуточного анализа сайта: {results}. "
    "Объедини их и выдай итоговый анализ сайта. Ответ должен содержать: краткий "
    "анализ и сделанные выводы. Обязательно укажи определённый тип сайта "
    "(например: лендинг, корпоративный сайт, блог, новостной портал, "
    "интернет-магазин, маркетплейс, SaaS-сервис, справочник, форум) и краткое "
    "объяснение, почему выбран именно этот тип."
)
FINAL_USER_PROMPT = (
    "Сформируй итоговый анализ сайта по результатам промежуточного анализа."
)
FINAL_JSON_STANDARD = (
    '{"type": "<тип сайта>", "reason": "<краткое объяснение выбора типа>", '
    '"analysis": "<краткий анализ содержимого>", '
    '"conclusions": ["<вывод 1>", "<вывод 2>"], '
    '"examples": [{"title": "<пример>", "description": "<пояснение>"}]}'
)


class SiteFetchError(RuntimeError):
    """Сайт не удалось скачать или разобрать."""


def _page_text_limit() -> int:
    return int(os.getenv("PAGE_TEXT_LIMIT", str(DEFAULT_PAGE_TEXT_LIMIT)))


def _fetch_timeout() -> float:
    return float(os.getenv("FETCH_TIMEOUT", str(DEFAULT_FETCH_TIMEOUT)))


def _min_text_chars() -> int:
    """Минимум знаков текста, чтобы страница считалась пригодной для анализа."""
    return int(os.getenv("MIN_TEXT_CHARS", str(DEFAULT_MIN_TEXT_CHARS)))


def _allow_private_urls() -> bool:
    return os.getenv("ALLOW_PRIVATE_URLS", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def assert_public_url(url: str) -> None:
    """Проверяет схему и запрещает запросы к локальным/приватным адресам (SSRF)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SiteFetchError("Поддерживаются только ссылки http:// или https://.")
    if not parsed.hostname:
        raise SiteFetchError("В ссылке не указано имя хоста.")

    if _allow_private_urls():
        return

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SiteFetchError(f"Не удалось разрешить имя хоста {parsed.hostname}.") from exc

    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if not ip.is_global:
            raise SiteFetchError(
                "Ссылка ведёт на локальный или приватный адрес — такие запросы запрещены."
            )


def fetch_html(url: str) -> str:
    """Скачивает HTML-страницу по URL."""
    assert_public_url(url)
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=_fetch_timeout(),
            headers=REQUEST_HEADERS,
        ) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        raise SiteFetchError(f"Не удалось скачать сайт: {exc}") from exc

    # Проверяем и конечный адрес после редиректов.
    assert_public_url(str(response.url))

    if response.status_code >= 400:
        raise SiteFetchError(f"Сайт ответил HTTP {response.status_code}.")
    if not response.content:
        raise SiteFetchError("Сайт вернул пустой ответ.")

    content_type = response.headers.get("content-type", "").lower()
    if content_type and "html" not in content_type and "xml" not in content_type:
        raise SiteFetchError(
            f"Ссылка ведёт не на HTML-страницу (Content-Type: {content_type})."
        )
    return response.text


def extract_text(html: str) -> str:
    """Очищает HTML от тегов и возвращает видимый текст."""
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception as exc:  # pragma: no cover - защитный сценарий
        raise SiteFetchError(f"Не удалось разобрать HTML: {exc}") from exc

    for tag in soup.find_all(REMOVED_TAGS):
        tag.decompose()

    text = soup.get_text(separator="\n")
    lines = [
        re.sub(r"[ \t ]+", " ", line).strip()
        for line in text.splitlines()
    ]
    cleaned = "\n".join(line for line in lines if line)

    limit = _page_text_limit()
    if len(cleaned) > limit:
        cleaned = cleaned[:limit]
    return cleaned


def extract_meta_text(html: str) -> str:
    """Достаёт title и описания из meta — резерв, если видимого текста нет.

    Так бывает у страниц, которые целиком собираются JavaScript: в HTML
    остаются только заголовок и метаданные.
    """
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception:  # pragma: no cover - защитный сценарий
        return ""

    parts: List[str] = []
    if soup.title:
        title = soup.title.get_text(" ", strip=True)
        if title:
            parts.append(title)

    meta_variants = (
        {"name": "description"},
        {"property": "og:description"},
        {"name": "og:description"},
    )
    for attrs in meta_variants:
        tag = soup.find("meta", attrs=attrs)
        if tag:
            content = str(tag.get("content") or "").strip()
            if content:
                parts.append(content)

    # Убираем дубли, сохраняя порядок.
    unique = list(dict.fromkeys(parts))
    return "\n".join(unique)[: _page_text_limit()]


def empty_page_error() -> SiteFetchError:
    """Понятная ошибка для страниц без видимого текста."""
    return SiteFetchError(
        "Сайт вернул страницу без видимого текста: контент загружается через "
        "JavaScript или включена защита от ботов. Без браузера такую страницу "
        "проанализировать нельзя. Попробуйте другую страницу сайта или другой сайт."
    )


def _plan_steps(client: LLMClient, text: str) -> List[str]:
    """Получает у LLM план анализа и нормализует список шагов."""
    try:
        plan = client.chat_json(
            PLANNER_SYSTEM_PROMPT,
            PLANNER_USER_PROMPT.format(text=text),
            PLANNER_JSON_STANDARD,
        )
    except LLMError as exc:
        raise LLMError(f"Не удалось получить план анализа: {exc}") from exc

    steps = _coerce_steps(plan)
    if not steps:
        raise LLMError("Модель не вернула шаги анализа.")
    return steps[:MAX_STEPS]


def _coerce_steps(plan: Any) -> List[str]:
    """Приводит ответ модели к списку непустых строк-шагов."""
    raw: Any = plan.get("steps") if isinstance(plan, dict) else plan
    if isinstance(raw, dict):
        raw = list(raw.values())
    if not isinstance(raw, list):
        return []

    steps: List[str] = []
    for item in raw:
        if isinstance(item, str):
            value = item.strip()
        elif isinstance(item, dict):
            value = str(
                item.get("instruction")
                or item.get("step")
                or item.get("title")
                or item.get("description")
                or ""
            ).strip()
        else:
            value = str(item).strip()
        if value:
            steps.append(value)

    # Убираем дубли, сохраняя порядок.
    return list(dict.fromkeys(steps))


def analyze_site(url: str, client: Optional[LLMClient] = None) -> Dict[str, Any]:
    """Полный анализ сайта: текст → план → шаги → итоговый анализ."""
    llm = client or get_llm_client()

    html = fetch_html(url)
    text = extract_text(html)
    min_chars = _min_text_chars()
    if len(text) < min_chars:
        # Видимого текста мало или нет: возможно, страница собирается JavaScript.
        # Добавляем заголовок и метаданные, а если и их не хватает — объясняем причину.
        meta_text = extract_meta_text(html)
        merged_lines = list(
            dict.fromkeys([*text.splitlines(), *meta_text.splitlines()])
        )
        merged = "\n".join(line for line in merged_lines if line).strip()
        if len(merged) >= min_chars:
            logger.info(
                "У %s мало видимого текста, добавляем title/description (итого %s символов)",
                url,
                len(merged),
            )
            text = merged
        else:
            logger.info(
                "Страница %s непригодна для анализа: текста %s символов, с метаданными %s",
                url,
                len(text),
                len(merged),
            )
            raise empty_page_error()

    steps = _plan_steps(llm, text)

    intermediate_results: List[Dict[str, str]] = []
    for index, step in enumerate(steps, start=1):
        logger.info("Анализ %s: шаг %s/%s", url, index, len(steps))
        try:
            step_result = llm.chat_with_system(step, text)
        except LLMError as exc:
            raise LLMError(f"Шаг {index} не выполнен: {exc}") from exc
        intermediate_results.append({"step": step, "result": step_result})

    final_system = FINAL_SYSTEM_PROMPT.format(
        results=json.dumps(intermediate_results, ensure_ascii=False)
    )
    final_analysis = llm.chat_json(
        final_system,
        FINAL_USER_PROMPT,
        FINAL_JSON_STANDARD,
    )

    return {
        "url": url,
        "steps": steps,
        "intermediate_results": intermediate_results,
        "final_analysis": final_analysis,
    }
