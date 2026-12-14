import asyncio
import logging
import unittest
from types import SimpleNamespace
from unittest import mock

from ..core import chat
from ..core.chat import chat_with_model, execute_chat_with_input_moderation
from ..services.moderation import ModerationAction


class _CooldownAllow:
    def __init__(self, events):
        self.events = events

    def should_wait_message(self, context_key, now, cooldown):
        _ = (context_key, now, cooldown)
        self.events.append("cooldown_check")
        return None

    def record(self, context_key, now):
        _ = (context_key, now)
        self.events.append("cooldown_record")


class _CooldownBlock:
    def should_wait_message(self, context_key, now, cooldown):
        _ = (context_key, now, cooldown)
        return "Please wait 1s before sending another request."

    def record(self, context_key, now):
        raise AssertionError(
            "record should not be called when cooldown blocks"
        )


class CoreChatTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_slow_generation_reports_once_after_moderation(self):
        status = asyncio.Event()
        notify = mock.Mock(side_effect=status.set)

        async def moderate(*args, **kwargs):
            await asyncio.sleep(0)
            notify.assert_not_called()
            return ModerationAction.ALLOW

        async def generate(*args, **kwargs):
            notify.assert_not_called()
            await status.wait()
            return "ok"

        with mock.patch.object(chat, "_GENERATION_STATUS_DELAY", 0):
            reply = await asyncio.wait_for(
                execute_chat_with_input_moderation(
                    "hello",
                    context_key="#chan:alice",
                    config={"cooldown": 5, "max_tokens": 10},
                    cooldown_manager=_CooldownAllow([]),
                    moderate_prompt_fn=moderate,
                    chat_with_model_fn=generate,
                    on_slow_generation=notify,
                ),
                timeout=1,
            )
        self.assertEqual(reply, "ok")
        notify.assert_called_once_with()

    async def test_generation_timer_is_cancelled_on_completion_or_error(self):
        for error in (None, RuntimeError, asyncio.CancelledError):
            with self.subTest(error=error):
                notify = mock.Mock()
                timer = mock.Mock()
                loop = asyncio.get_running_loop()
                generate = mock.AsyncMock(return_value="ok", side_effect=error)
                with mock.patch.object(loop, "call_later", return_value=timer):
                    request = execute_chat_with_input_moderation(
                        "hello",
                        context_key="#chan:alice",
                        config={"cooldown": 5, "max_tokens": 10},
                        cooldown_manager=_CooldownAllow([]),
                        moderate_prompt_fn=mock.AsyncMock(
                            return_value=ModerationAction.ALLOW
                        ),
                        chat_with_model_fn=generate,
                        on_slow_generation=notify,
                    )
                    if error is None:
                        self.assertEqual(await request, "ok")
                    else:
                        with self.assertRaises(error):
                            await request
                timer.cancel.assert_called_once_with()
                notify.assert_not_called()

    async def test_gate_order_and_success_path(self):
        events = []

        def fake_count_tokens(text):
            _ = text
            events.append("count_tokens")
            return 2

        async def fake_moderation(text, **kwargs):
            self.assertEqual(kwargs["mode"], "shadow")
            events.append("moderation")
            return ModerationAction.ALLOW

        async def fake_chat_with_model(
            user_request, context_key, config, *, audit
        ):
            _ = (user_request, context_key, config)
            events.append("chat")
            return "ok"

        response = await execute_chat_with_input_moderation(
            "hello there",
            context_key="#chan:alice",
            config={"cooldown": 5, "max_tokens": 10},
            cooldown_manager=_CooldownAllow(events),
            moderation_mode="shadow",
            moderate_prompt_fn=fake_moderation,
            chat_with_model_fn=fake_chat_with_model,
            count_tokens_fn=fake_count_tokens,
            now_fn=lambda: 100.0,
        )

        self.assertEqual(response, "ok")
        self.assertEqual(
            events,
            [
                "cooldown_check",
                "cooldown_record",
                "count_tokens",
                "moderation",
                "chat",
            ],
        )

    async def test_cooldown_blocks_early(self):
        response = await execute_chat_with_input_moderation(
            "hello",
            context_key="#chan:alice",
            config={"cooldown": 5, "max_tokens": 10},
            cooldown_manager=_CooldownBlock(),
            now_fn=lambda: 100.0,
        )
        self.assertIn("Please wait", response)

    async def test_token_limit_blocks_before_moderation(self):
        events = []

        async def fake_moderation(_text, **_kwargs):
            events.append("moderation")
            return ModerationAction.ALLOW

        async def fake_chat_with_model(_a, _b, _c):
            events.append("chat")
            return "ok"

        response = await execute_chat_with_input_moderation(
            "too many tokens",
            context_key="#chan:alice",
            config={"cooldown": 5, "max_tokens": 1},
            cooldown_manager=_CooldownAllow(events),
            moderate_prompt_fn=fake_moderation,
            chat_with_model_fn=fake_chat_with_model,
            count_tokens_fn=lambda _text: 2,
            now_fn=lambda: 100.0,
        )

        self.assertIn("exceeds the max token limit", response)
        self.assertEqual(events, ["cooldown_check", "cooldown_record"])

    async def test_moderation_blocks_before_chat(self):
        events = []
        notify = mock.Mock()

        async def fake_moderation(_text, **_kwargs):
            events.append("moderation")
            return ModerationAction.BLOCK

        async def fake_chat_with_model(_a, _b, _c):
            events.append("chat")
            return "ok"

        response = await execute_chat_with_input_moderation(
            "hello",
            context_key="#chan:alice",
            config={"cooldown": 5, "max_tokens": 10},
            cooldown_manager=_CooldownAllow(events),
            moderate_prompt_fn=fake_moderation,
            chat_with_model_fn=fake_chat_with_model,
            on_slow_generation=notify,
            count_tokens_fn=lambda _text: 2,
            now_fn=lambda: 100.0,
        )

        self.assertIn("flagged as inappropriate", response)
        notify.assert_not_called()
        self.assertEqual(
            events, ["cooldown_check", "cooldown_record", "moderation"]
        )

    async def test_deferred_moderation_never_calls_chat(self):
        for action, message in (
            (ModerationAction.NEEDS_REVIEW, "Could you clarify"),
            (ModerationAction.RETRY, "Please try again shortly"),
        ):
            with self.subTest(action=action):
                generate = mock.AsyncMock()
                notify = mock.Mock()
                response = await execute_chat_with_input_moderation(
                    "ambiguous attribution",
                    context_key="#chan:alice",
                    config={"cooldown": 5, "max_tokens": 10},
                    cooldown_manager=_CooldownAllow([]),
                    moderate_prompt_fn=mock.AsyncMock(return_value=action),
                    chat_with_model_fn=generate,
                    on_slow_generation=notify,
                )
                self.assertIn(message, response)
                generate.assert_not_awaited()
                notify.assert_not_called()

    async def test_empty_completion_audits_metadata_only(self):
        for reason, refusal, expected in (
            ("length", None, "ran out of reply tokens"),
            ("stop", "private refusal text", "declined to answer"),
            ("content_filter", None, "declined to answer"),
            ("unexpected upstream text", None, ""),
        ):
            with self.subTest(reason=reason):
                history = []
                audit = logging.Logger("trial")
                response = SimpleNamespace(
                    model="gpt-5.6-luna",
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=None, refusal=refusal
                            ),
                            finish_reason=reason,
                        )
                    ],
                    usage=SimpleNamespace(
                        completion_tokens=1274,
                        completion_tokens_details=SimpleNamespace(
                            reasoning_tokens=1274
                        ),
                    ),
                )
                with (
                    self.assertLogs(audit) as records,
                    mock.patch(
                        "asyncio.to_thread",
                        new=mock.AsyncMock(return_value=response),
                    ),
                ):
                    reply = await chat_with_model(
                        "private prompt",
                        "private context",
                        {"botnick": "Assistant", "language": "Australian"},
                        audit=audit,
                        get_history_fn=lambda *_: history,
                        trim_history_fn=lambda _: history,
                        ensure_openai_client_fn=mock.Mock(),
                    )
                if expected:
                    self.assertIn(expected, reply)
                else:
                    self.assertEqual(reply, "")
                self.assertEqual(
                    [entry["role"] for entry in history], ["user"]
                )
                entry = records.output[0]
                self.assertIn("event=empty_chat_completion", entry)
                self.assertIn("reasoning_tokens=1274 token_limit=1274", entry)
                for secret in ("private", "unexpected upstream text"):
                    self.assertNotIn(secret, entry)
