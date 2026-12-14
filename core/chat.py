from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

import supybot.log as log

from ..core.text import clean_output, count_tokens, is_likely_math
from ..services.moderation import ModerationAction, moderate_prompt
from ..services.openai_client import (
    chat_completion_token_limit,
    create_chat_completion_with_fallback,
    ensure_openai_client,
)
from ..state.memory import get_user_history, trim_history

_FINISH_REASONS = frozenset(
    {"stop", "length", "content_filter", "tool_calls", "function_call"}
)
_GENERATION_STATUS_DELAY = 3.0


class _ChatWithModel(Protocol):
    async def __call__(
        self,
        user_message: str,
        context_key: str,
        config: dict[str, Any],
        /,
        *,
        audit: logging.Logger | None,
    ) -> str: ...


async def chat_with_model(
    user_message: str,
    context_key: str,
    config: dict[str, Any],
    *,
    audit: logging.Logger | None = None,
    get_history_fn: Callable[
        [str, str], list[dict[str, str]]
    ] = get_user_history,
    trim_history_fn: Callable[[str], list[dict[str, str]]] = trim_history,
    ensure_openai_client_fn: Callable[[], Any] = ensure_openai_client,
    create_completion_fn: Callable[
        ..., Any
    ] = create_chat_completion_with_fallback,
) -> str:
    math_mode = is_likely_math(user_message)

    if math_mode:
        system_prompt = (
            "Your name is {botnick}. "
            "Use {language} English conventions. "
            "Solve maths/word problems clearly. "
            "Return the final solution in NO MORE THAN 6 LINES. "
            "Prefer short equations and a final answer line. "
            "Do not use LaTeX; use plain text."
        ).format(botnick=config["botnick"], language=config["language"])
        max_tokens = 300
        temperature = 0.2
    else:
        system_prompt = (
            "Your name is {botnick}. "
            "Answer using {language} English conventions. "
            "Be concise, friendly, and conversational."
        ).format(botnick=config["botnick"], language=config["language"])
        max_tokens = 250
        temperature = 0.6

    history = get_history_fn(context_key, system_prompt)
    history.append({"role": "user", "content": user_message})
    history = trim_history_fn(context_key)

    try:
        openai_client = ensure_openai_client_fn()
        response = await asyncio.to_thread(
            create_completion_fn,
            openai_client,
            messages=history,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=0.9,
        )

        choice = response.choices[0] if response.choices else None
        message = choice.message if choice is not None else None
        reply = (getattr(message, "content", None) or "").strip()
        cleaned_reply = clean_output(reply)
        if not cleaned_reply:
            reason = getattr(choice, "finish_reason", None)
            refused = bool(getattr(message, "refusal", None))
            usage = getattr(response, "usage", None)
            details = getattr(usage, "completion_tokens_details", None)
            completion_tokens = getattr(usage, "completion_tokens", None)
            reasoning_tokens = getattr(details, "reasoning_tokens", None)
            if audit is not None:
                model = getattr(response, "model", None)
                token_limit = (
                    chat_completion_token_limit(model, max_tokens)
                    if isinstance(model, str)
                    else None
                )
                audit.info(
                    "event=empty_chat_completion finish_reason=%s refused=%s "
                    "completion_tokens=%s reasoning_tokens=%s token_limit=%s",
                    reason if reason in _FINISH_REASONS else "unknown",
                    refused,
                    (
                        completion_tokens
                        if type(completion_tokens) is int
                        else "-"
                    ),
                    reasoning_tokens if type(reasoning_tokens) is int else "-",
                    token_limit if token_limit is not None else "-",
                )
            if refused or reason == "content_filter":
                return "The AI declined to answer this request."
            if reason == "length":
                return "The AI ran out of reply tokens before producing an answer."
            return ""
        history.append({"role": "assistant", "content": reply})
        return cleaned_reply

    except Exception as error:
        log.error(
            "[Asyncio] OpenAI API error for {}: {}".format(context_key, error),
            exc_info=True,
        )
        return "Sorry, I ran into an API error. Please try again."


async def execute_chat_with_input_moderation(
    user_request: str,
    context_key: str,
    config: dict[str, Any],
    *,
    cooldown_manager: Any,
    moderation_mode: str = "baseline",
    audit: logging.Logger | None = None,
    log_shadow_prompt: bool = False,
    on_slow_generation: Callable[[], None] | None = None,
    moderate_prompt_fn: Callable[..., Any] = moderate_prompt,
    chat_with_model_fn: _ChatWithModel = chat_with_model,
    count_tokens_fn: Callable[[str | None], int] = count_tokens,
    now_fn: Callable[[], float] = time.time,
) -> str:
    now = now_fn()
    msg_wait = cooldown_manager.should_wait_message(
        context_key, now, config["cooldown"]
    )
    if msg_wait:
        return msg_wait

    cooldown_manager.record(context_key, now)

    prompt_tokens = count_tokens_fn(user_request)
    if prompt_tokens > config["max_tokens"]:
        return (
            "Error: Your input exceeds the max token limit of "
            "{max_tokens} (you used {used})."
        ).format(max_tokens=config["max_tokens"], used=prompt_tokens)

    action = await moderate_prompt_fn(
        user_request,
        mode=moderation_mode,
        reviewer_timeout=min(8.0, config.get("api_timeout", 45) / 4),
        audit=audit,
        log_shadow_prompt=log_shadow_prompt,
    )
    if action == ModerationAction.BLOCK:
        return "I'm sorry, but your input has been flagged as inappropriate."
    if action == ModerationAction.NEEDS_REVIEW:
        return (
            "I couldn't tell what you meant. Could you clarify your request?"
        )
    if action == ModerationAction.RETRY:
        return "I couldn't complete the moderation check. Please try again shortly."

    status_timer = None
    if on_slow_generation is not None:
        status_timer = asyncio.get_running_loop().call_later(
            _GENERATION_STATUS_DELAY, on_slow_generation
        )
    try:
        return await chat_with_model_fn(
            user_request, context_key, config, audit=audit
        )
    finally:
        if status_timer is not None:
            status_timer.cancel()
