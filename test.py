###
# Copyright (c) 2026, Barry Suridge
# All rights reserved.
###

import unittest
from functools import partial
from pathlib import Path
from threading import Event
from unittest.mock import AsyncMock, patch

from supybot import callbacks, conf, plugin as plugin_loader
from supybot.test import PluginTestCase

from .services.moderation import ModerationResult, moderate_prompt
from .tests.test_config_runtime import ConfigRuntimeTestCase
from .tests.test_cooldown import CooldownManagerTestCase
from .tests.test_core_chat import CoreChatTestCase
from .tests.test_core_limits import CoreLimitsTestCase
from .tests.test_core_text import CoreTextTestCase
from .tests.test_services_moderation import ServicesModerationTestCase
from .tests.test_services_openai_client import (
    ServicesOpenAIClientTestCase,
)
from .tests.test_state_memory import StateMemoryTestCase

__all__ = [
    "AsyncioTestCase",
    "AsyncioSmokeTestCase",
    "ConfigRuntimeTestCase",
    "CooldownManagerTestCase",
    "CoreChatTestCase",
    "CoreLimitsTestCase",
    "CoreTextTestCase",
    "ServicesModerationTestCase",
    "ServicesOpenAIClientTestCase",
    "StateMemoryTestCase",
]


class AsyncioTestCase(PluginTestCase):
    plugins = ("Asyncio",)

    def test_reload_refreshes_chat_handler(self):
        from . import plugin
        from .core import chat

        previous_handler = chat.execute_chat_with_input_moderation
        plugin_loader.loadPluginModule("Asyncio")
        self.assertIsNot(
            chat.execute_chat_with_input_moderation, previous_handler
        )
        self.assertIs(
            plugin.execute_chat_with_input_moderation,
            chat.execute_chat_with_input_moderation,
        )

    def test_chat_moderation_blocks_before_model_call(self):
        from . import plugin
        from .core import chat

        log_path = Path(conf.supybot.directories.log()) / "asyncio.log"
        self.assertIn("Asyncio moderation audit started", log_path.read_text())
        finished = Event()
        replies = []
        reply = callbacks.NestedCommandsIrcProxy.reply
        first_pass = AsyncMock(return_value=ModerationResult(True, ("hate",)))
        moderate = partial(moderate_prompt, first_pass_fn=first_pass)

        def record_reply(proxy, message, **kwargs):
            result = reply(proxy, message, **kwargs)
            replies.append(message)
            if len(replies) == 2:
                finished.set()
            return result

        with (
            patch.object(plugin, "ensure_openai_client"),
            patch.object(chat, "ensure_openai_client") as chat_client,
            patch.object(
                callbacks.NestedCommandsIrcProxy, "reply", record_reply
            ),
            patch.object(
                plugin,
                "execute_chat_with_input_moderation",
                partial(
                    chat.execute_chat_with_input_moderation,
                    moderate_prompt_fn=moderate,
                ),
            ),
        ):
            self.assertResponse(
                "chat example prompt", "Checking your message..."
            )
            self.assertTrue(finished.wait(self.timeout), replies)
            self.assertIn("flagged as inappropriate", replies[-1])
        first_pass.assert_awaited_once_with("example prompt")
        chat_client.assert_not_called()
        self.assertIn(
            "baseline=block proposed=block final=block", log_path.read_text()
        )


class AsyncioSmokeTestCase(unittest.TestCase):
    def test_plugin_module_exports_class(self):
        from . import plugin

        self.assertTrue(hasattr(plugin, "Class"))


# vim:set shiftwidth=4 tabstop=4 expandtab textwidth=79:
