"""HTTP-ручки для работы с LLM и анализа сайта."""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.services.analyzer import SiteFetchError
from app.services.analyzer import analyze_site as run_site_analysis
from app.services.llm_client import LLMError, get_llm_client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["llm"])


class ChatRequest(BaseModel):
    """Запрос к модели без системного промпта."""

    prompt: str = Field(..., min_length=1, description="Текст запроса к модели")


class ChatWithSystemRequest(BaseModel):
    """Запрос к модели с системным промптом."""

    system_prompt: str = Field(..., min_length=1, description="Системный промпт")
    user_prompt: str = Field(..., min_length=1, description="Запрос пользователя")


class ChatJsonRequest(ChatWithSystemRequest):
    """Запрос со структурированным (JSON) ответом."""

    jsonStandard: str | None = Field(
        default=None,
        description="Подсказка формата ответа: JSON Schema или пример JSON",
    )


class AnalyzeRequest(BaseModel):
    """Запрос анализа сайта."""

    url: str = Field(..., min_length=3, description="Ссылка на сайт")


def _llm_http_error(exc: Exception) -> HTTPException:
    """Превращает ошибку LLM в HTTP 502."""
    logger.warning("Ошибка LLM: %s", exc)
    return HTTPException(status_code=502, detail=str(exc))


@router.post("/chat")
async def chat(request: ChatRequest) -> Dict[str, str]:
    """Простой запрос к модели."""
    try:
        answer = await run_in_threadpool(get_llm_client().chat, request.prompt)
    except LLMError as exc:
        raise _llm_http_error(exc) from exc
    return {"response": answer}


@router.post("/chat-with-system")
async def chat_with_system(request: ChatWithSystemRequest) -> Dict[str, str]:
    """Запрос к модели с системным промптом."""
    try:
        answer = await run_in_threadpool(
            get_llm_client().chat_with_system,
            request.system_prompt,
            request.user_prompt,
        )
    except LLMError as exc:
        raise _llm_http_error(exc) from exc
    return {"response": answer}


@router.post("/chat-json")
async def chat_json(request: ChatJsonRequest) -> Dict[str, Any]:
    """Запрос к модели с ответом в формате JSON."""
    try:
        answer = await run_in_threadpool(
            get_llm_client().chat_json,
            request.system_prompt,
            request.user_prompt,
            request.jsonStandard,
        )
    except LLMError as exc:
        raise _llm_http_error(exc) from exc
    return {"response": answer}


@router.post("/analyze-site")
async def analyze_site(request: AnalyzeRequest) -> Dict[str, Any]:
    """Скачивает сайт, анализирует его по шагам и возвращает итог."""
    try:
        return await run_in_threadpool(run_site_analysis, request.url)
    except SiteFetchError as exc:
        logger.info("Сайт не обработан (%s): %s", request.url, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMError as exc:
        raise _llm_http_error(exc) from exc
