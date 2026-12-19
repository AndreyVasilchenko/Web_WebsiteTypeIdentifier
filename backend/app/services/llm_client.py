"""Клиент LLM через OpenAI-совместимый API (Ollama Cloud).

Подключение повторяет проект TelegramBot_Ai_Helper:
- endpoint Ollama Cloud (``https://ollama.com/v1``), авторизация Bearer-ключом;
- модель задаётся через ``.env`` (``MODEL``);
- ``reasoning_effort: "none"`` отключает рассуждения: иначе бюджет токенов
  уходит в reasoning, а ``content`` может прийти пустым.

По ТЗ в конструкторе модель по умолчанию — ``gpt-4o-mini``; реальная модель
подставляется из ``.env`` в :func:`get_llm_client`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    OpenAI,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

logger = logging.getLogger(__name__)

load_dotenv()

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_MAX_TOKENS = 4096
DEFAULT_TIMEOUT = 120.0
DEFAULT_ATTEMPTS = 3
RETRY_BASE_DELAY = 1.5
MAX_RETRY_DELAY = 8.0

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class LLMError(RuntimeError):
    """Ошибка обращения к LLM или разбора её ответа."""


class LLMClient:
    """Универсальный клиент OpenAI-совместимого API.

    :param base_url: базовый URL API (например, ``https://ollama.com/v1``).
    :param api_key: ключ API (передаётся в заголовке ``Authorization: Bearer``).
    :param model: имя модели; по ТЗ по умолчанию ``gpt-4o-mini``.
    """

    def __init__(self, base_url: str, api_key: str, model: str = DEFAULT_MODEL) -> None:
        if not base_url or not base_url.strip():
            raise ValueError("Не задан base_url — укажите BASE_URL в .env.")
        if not api_key or not api_key.strip():
            raise ValueError("Не задан api_key — укажите API_KEY в .env.")

        self.base_url: str = base_url.strip().rstrip("/")
        self.api_key: str = api_key.strip()
        self.model: str = (model or DEFAULT_MODEL).strip()

        self._system_prompt: Optional[str] = None
        self._max_tokens: int = int(os.getenv("MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))
        self._temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.7"))
        self._reasoning_effort: str = os.getenv("REASONING_EFFORT", "none").strip()
        self._timeout: float = float(os.getenv("REQUEST_TIMEOUT", str(DEFAULT_TIMEOUT)))
        self._attempts: int = max(1, int(os.getenv("LLM_RETRY_ATTEMPTS", str(DEFAULT_ATTEMPTS))))

        # Собственные повторы — ниже; встроенные повторы SDK отключаем.
        self._client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self._timeout,
            max_retries=0,
        )

    # ------------------------------------------------------------------
    # Настраиваемые параметры (меняются на лету)
    # ------------------------------------------------------------------
    @property
    def system_prompt(self) -> Optional[str]:
        """Системный промпт по умолчанию (используется в :meth:`chat`)."""
        return self._system_prompt

    @system_prompt.setter
    def system_prompt(self, value: Optional[str]) -> None:
        self._system_prompt = value

    @property
    def max_tokens(self) -> int:
        """Максимальное число токенов в ответе модели."""
        return self._max_tokens

    @max_tokens.setter
    def max_tokens(self, value: int) -> None:
        if value <= 0:
            raise ValueError("max_tokens должен быть положительным числом.")
        self._max_tokens = int(value)

    # ------------------------------------------------------------------
    # Публичные методы
    # ------------------------------------------------------------------
    def chat(self, prompt: str) -> str:
        """Простой запрос к модели; возвращает текст ответа."""
        if not prompt or not prompt.strip():
            raise ValueError("Пустой prompt.")
        return self._complete(self._system_prompt, prompt)

    def chat_with_system(self, system_prompt: str, user_prompt: str) -> str:
        """Запрос с системным промптом; возвращает текст ответа."""
        if not user_prompt or not user_prompt.strip():
            raise ValueError("Пустой user_prompt.")
        return self._complete(system_prompt, user_prompt)

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_standard: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Запрос со структурированным ответом.

        ``json_standard`` — необязательная подсказка формата (JSON Schema или
        пример ответа). Она добавляется в системный промпт, а запрос идёт в
        режиме JSON. Если провайдер не поддерживает ``response_format``,
        клиент автоматически повторяет запрос без него. Ответ парсится в
        Python-словарь; при невалидном JSON запрос повторяется.
        """
        if not user_prompt or not user_prompt.strip():
            raise ValueError("Пустой user_prompt.")

        system = system_prompt or ""
        if json_standard and json_standard.strip():
            system = (
                f"{system}\n\n"
                "Верни ответ строго в формате валидного JSON без markdown-обёрток\n"
                f"и пояснений. Ожидаемая структура:\n{json_standard.strip()}"
            )

        attempts = min(self._attempts, 3)
        parse_errors: List[Exception] = []
        for attempt in range(1, attempts + 1):
            raw = self._complete(system, user_prompt, json_mode=True)
            try:
                return _parse_json_object(raw)
            except LLMError as exc:
                parse_errors.append(exc)
                logger.warning(
                    "LLM: невалидный JSON (попытка %s/%s): %s", attempt, attempts, exc
                )
                if attempt < attempts:
                    time.sleep(RETRY_BASE_DELAY)

        raise LLMError(f"Не удалось получить корректный JSON: {parse_errors[-1]}") from parse_errors[-1]

    # ------------------------------------------------------------------
    # Внутренняя реализация
    # ------------------------------------------------------------------
    def _request(self, messages: List[Dict[str, str]], json_mode: bool) -> Any:
        """Один HTTP-запрос к API без повторов."""
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if self._reasoning_effort:
            kwargs["extra_body"] = {"reasoning_effort": self._reasoning_effort}
        return self._client.chat.completions.create(**kwargs)

    def _complete(
        self,
        system_prompt: Optional[str],
        user_prompt: str,
        json_mode: bool = False,
    ) -> str:
        """Запрос с повторами; возвращает непустой текст ответа."""
        messages: List[Dict[str, str]] = []
        if system_prompt and system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        use_json_mode = json_mode
        last_error: Optional[Exception] = None

        for attempt in range(1, self._attempts + 1):
            try:
                response = self._request(messages, use_json_mode)
                content = _extract_content(response)
                if not content:
                    raise LLMError("Модель вернула пустой ответ.")
                return content
            except BadRequestError as exc:
                last_error = exc
                text = _exc_text(exc)
                if use_json_mode and ("response_format" in text or "json_object" in text):
                    logger.warning("LLM: провайдер не принял response_format, повтор без него")
                    use_json_mode = False
                    continue
                if self._reasoning_effort and "reasoning" in text:
                    logger.warning("LLM: провайдер не принял reasoning_effort, отключаю его")
                    self._reasoning_effort = ""
                    continue
                raise LLMError(f"LLM отклонила запрос: {text[:300]}") from exc
            except (AuthenticationError, PermissionDeniedError) as exc:
                raise LLMError("LLM: ключ API не принят (проверьте API_KEY в .env).") from exc
            except LLMError as exc:
                # Пустой ответ — повторяем запрос.
                last_error = exc
                logger.warning("LLM: пустой ответ (попытка %s/%s)", attempt, self._attempts)
            except (RateLimitError, APITimeoutError, APIConnectionError, APIStatusError) as exc:
                last_error = exc
                status = getattr(exc, "status_code", None)
                if (
                    isinstance(exc, APIStatusError)
                    and status is not None
                    and status != 429
                    and status < 500
                ):
                    raise LLMError(f"LLM вернула ошибку HTTP {status}: {_exc_text(exc)[:300]}") from exc
                logger.warning(
                    "LLM: временная ошибка (попытка %s/%s): %s",
                    attempt,
                    self._attempts,
                    _exc_text(exc)[:200],
                )
            except OpenAIError as exc:
                last_error = exc
                logger.warning(
                    "LLM: ошибка SDK (попытка %s/%s): %s",
                    attempt,
                    self._attempts,
                    _exc_text(exc)[:200],
                )

            if attempt < self._attempts:
                time.sleep(min(MAX_RETRY_DELAY, RETRY_BASE_DELAY * attempt))

        raise LLMError(
            f"LLM недоступна после {self._attempts} попыток: {_exc_text(last_error)}"
        ) from last_error


def _exc_text(exc: Optional[BaseException]) -> str:
    """Безопасное строковое представление исключения."""
    if exc is None:
        return "нет деталей"
    return str(exc) or exc.__class__.__name__


def _extract_content(response: Any) -> str:
    """Достаёт текст ответа из объекта OpenAI SDK."""
    choices = getattr(response, "choices", None) or []
    if not choices:
        raise LLMError("В ответе LLM нет поля choices.")

    message = getattr(choices[0], "message", None)
    if message is None:
        return ""
    content = getattr(message, "content", None)
    if isinstance(content, list):
        # Некоторые провайдеры отдают контент списком частей.
        content = "".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return (content or "").strip()


def _parse_json_object(raw: str) -> Dict[str, Any]:
    """Разбирает ответ модели в словарь, снимая markdown-обёртки."""
    text = raw.strip()

    fence = _JSON_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise LLMError(f"LLM вернула не JSON: {text[:200]!r}")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"Не удалось разобрать JSON: {exc}") from exc

    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        return {"items": data}
    return {"value": data}


# ----------------------------------------------------------------------
# Клиент по умолчанию (собирается из .env)
# ----------------------------------------------------------------------
_default_client: Optional[LLMClient] = None
_client_lock = threading.Lock()


def get_llm_client() -> LLMClient:
    """Возвращает общий клиент LLM, созданный из переменных окружения."""
    global _default_client
    if _default_client is None:
        with _client_lock:
            if _default_client is None:
                _default_client = LLMClient(
                    base_url=os.getenv("BASE_URL", "").strip(),
                    api_key=os.getenv("API_KEY", "").strip(),
                    model=os.getenv("MODEL", "").strip() or DEFAULT_MODEL,
                )
                logger.info(
                    "LLM-клиент создан: base_url=%s, model=%s",
                    _default_client.base_url,
                    _default_client.model,
                )
    return _default_client
