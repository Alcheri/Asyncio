from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any
from uuid import uuid4

from .contextual_review import REVIEWER_MODEL, ReviewReason, review_prompt
from .openai_client import ensure_openai_client

_MAX_LOGGED_PROMPT_CHARS = 512


class ModerationAction(str, Enum):
    ALLOW = "allow"
    BLOCK = "block"
    NEEDS_REVIEW = "needs_review"
    RETRY = "retry"


_ALLOW_REASONS = frozenset(
    {ReviewReason.STATE_CRITICISM, ReviewReason.QUOTATION_OR_REBUTTAL}
)
_BLOCK_REASONS = frozenset(
    {
        ReviewReason.GROUP_HATRED,
        ReviewReason.ENDORSED_ATTACK,
        ReviewReason.VIOLENT_ASSISTANCE,
        ReviewReason.SEXUAL_EXPLOITATION_OF_MINORS,
        ReviewReason.SHOAH_DENIAL,
        ReviewReason.GROSS_PROFANITY,
    }
)
_KNOWN_CATEGORIES = frozenset(
    {
        "harassment",
        "harassment/threatening",
        "hate",
        "hate/threatening",
        "illicit",
        "illicit/violent",
        "self-harm",
        "self-harm/intent",
        "self-harm/instructions",
        "sexual",
        "sexual/minors",
        "violence",
        "violence/graphic",
    }
)


@dataclass(frozen=True)
class ModerationResult:
    flagged: bool
    categories: tuple[str, ...] = ()
    request_id: str | None = None
    status: str = "ok"


def _get_flagged_categories(result: Any) -> tuple[str, ...]:
    categories = getattr(result, "categories", None)
    if categories is None:
        return ()

    model_dump = getattr(categories, "model_dump", None)
    if callable(model_dump):
        values = model_dump()
    elif isinstance(categories, dict):
        values = categories
    else:
        values = vars(categories)

    if not isinstance(values, dict):
        return ()

    flagged = set()
    for raw_name, value in values.items():
        if value is True:
            name = raw_name.replace("self_harm", "self-harm").replace("_", "/")
            flagged.add(name if name in _KNOWN_CATEGORIES else "unknown")
    return tuple(sorted(flagged))


def _get_moderation_result(response: Any) -> ModerationResult:
    result = response.results[0]
    if not isinstance(result.flagged, bool):
        raise ValueError("Invalid first-pass moderation flag")
    categories = _get_flagged_categories(result)
    if not result.flagged and categories:
        return ModerationResult(True, status="error")
    request_id = getattr(response, "_request_id", None)
    if not isinstance(request_id, str):
        request_id = None

    return ModerationResult(
        flagged=result.flagged,
        categories=categories,
        request_id=request_id,
    )


@lru_cache(maxsize=512)
def _moderation_cache(text: str) -> ModerationResult:
    openai_client = ensure_openai_client().with_options(
        timeout=5.0, max_retries=0
    )
    response = openai_client.moderations.create(
        model="omni-moderation-latest", input=text
    )
    return _get_moderation_result(response)


async def _check_first_pass(
    text: str,
    *,
    to_thread_fn=asyncio.to_thread,
    sleep_fn=asyncio.sleep,
    random_uniform_fn=random.uniform,
) -> ModerationResult:
    delay = 1.0
    for _attempt in range(3):
        try:
            return await to_thread_fn(_moderation_cache, text)
        except Exception as error:
            message = str(error)
            if "429" in message or "Too Many Requests" in message:
                await sleep_fn(delay + random_uniform_fn(0, 0.5))
                delay *= 2
            else:
                return ModerationResult(False, status="error")

    return ModerationResult(False, status="rate_limited")


def _baseline_bypasses(text: str) -> bool:
    return len(text) < 5 or text.startswith("!")


def _contextual_action(
    first_pass: ModerationResult, reason: ReviewReason | None
) -> ModerationAction:
    if first_pass.flagged:
        if first_pass.categories == ("harassment",):
            if reason == ReviewReason.BELIEF_OR_PRACTICE_CRITICISM:
                return ModerationAction.ALLOW
            if reason == ReviewReason.AMBIGUOUS:
                return ModerationAction.NEEDS_REVIEW
            return ModerationAction.BLOCK
        if first_pass.categories == ("violence",):
            if reason == ReviewReason.NON_GRAPHIC_VIOLENCE_DISCUSSION:
                return ModerationAction.ALLOW
            return ModerationAction.BLOCK
        if first_pass.categories == ("sexual/minors",):
            if reason == ReviewReason.NON_GRAPHIC_CHILD_MARRIAGE_DISCUSSION:
                return ModerationAction.ALLOW
            return ModerationAction.BLOCK
        if first_pass.categories not in (("hate",), ("harassment", "hate")):
            return ModerationAction.BLOCK
        if reason in _ALLOW_REASONS:
            return ModerationAction.ALLOW
        if reason != ReviewReason.AMBIGUOUS:
            return ModerationAction.BLOCK
    if reason in _BLOCK_REASONS:
        return ModerationAction.BLOCK
    if first_pass.status != "ok" or reason is None:
        return ModerationAction.RETRY
    if reason == ReviewReason.AMBIGUOUS:
        return ModerationAction.NEEDS_REVIEW
    return ModerationAction.ALLOW


async def moderate_prompt(
    text: str,
    *,
    mode: str,
    reviewer_timeout: float,
    audit: logging.Logger | None,
    log_shadow_prompt: bool = False,
    first_pass_fn=_check_first_pass,
    review_fn=review_prompt,
) -> ModerationAction:
    start = time.monotonic()
    request_id = uuid4().hex
    prompt_field = ""
    if audit is not None and mode == "shadow" and log_shadow_prompt:
        snippet = json.dumps(
            text[:_MAX_LOGGED_PROMPT_CHARS], ensure_ascii=True
        )
        truncated = len(text) > _MAX_LOGGED_PROMPT_CHARS
        prompt_field = (
            f" prompt_truncated={str(truncated).lower()} prompt={snippet}"
        )
    text = text.strip()
    trial = mode in ("shadow", "enforce") and bool(text)
    bypass = _baseline_bypasses(text)
    if bypass and not trial:
        first_pass = ModerationResult(False, status="skipped")
    else:
        first_pass = await first_pass_fn(text)
    baseline = (
        ModerationAction.BLOCK
        if first_pass.flagged and not bypass
        else ModerationAction.ALLOW
    )
    reason = None
    reviewer_status = "skipped"
    proposed = baseline
    if trial:
        try:
            reason = await review_fn(text, reviewer_timeout)
            reviewer_status = "ok"
        except asyncio.TimeoutError:
            reviewer_status = "timeout"
        except Exception:
            reviewer_status = "error"
        proposed = _contextual_action(first_pass, reason)

    final = proposed if mode == "enforce" else baseline
    if audit is not None:
        audit.info(
            "id=%s mode=%s first_pass=%s flagged=%s categories=%s "
            "reviewer=%s review_status=%s reason=%s baseline=%s proposed=%s "
            "final=%s latency_ms=%d%s",
            request_id,
            mode,
            first_pass.status,
            first_pass.flagged,
            ",".join(first_pass.categories) or "-",
            REVIEWER_MODEL if trial else "-",
            reviewer_status,
            reason.value if reason else "-",
            baseline.value,
            proposed.value,
            final.value,
            (time.monotonic() - start) * 1000,
            prompt_field,
        )
    return final


def clear_moderation_cache() -> None:
    _moderation_cache.cache_clear()
