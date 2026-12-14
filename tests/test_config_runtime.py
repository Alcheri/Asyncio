import unittest
from types import SimpleNamespace
from unittest.mock import patch

from supybot import conf, world

from ..config.runtime import (
    _clamp_int,
    get_moderation_mode,
    should_log_shadow_prompt,
)


class ConfigRuntimeTestCase(unittest.TestCase):
    def test_clamp_int_bounds_values(self):
        self.assertEqual(_clamp_int(-1, 1, 10), 1)
        self.assertEqual(_clamp_int(99, 1, 10), 10)
        self.assertEqual(_clamp_int(5, 1, 10), 5)

    def test_prompt_logging_requires_explicit_network_and_channel(self):
        setting = conf.supybot.plugins.Asyncio.shadowLogPrompts
        network = SimpleNamespace(network="ChatLounge")
        other = SimpleNamespace(network="OtherTest")
        with patch.object(world, "ircs", [network, other]):
            self.assertFalse(should_log_shadow_prompt("#Borg", "ChatLounge"))
            with setting.context(True):
                self.assertFalse(
                    should_log_shadow_prompt("#Borg", "ChatLounge")
                )
            with setting.get(":ChatLounge").context(True):
                self.assertFalse(
                    should_log_shadow_prompt("#Borg", "ChatLounge")
                )
            with setting.get(":ChatLounge").get("#Borg").context(True):
                self.assertTrue(
                    should_log_shadow_prompt("#Borg", "ChatLounge")
                )
                self.assertFalse(
                    should_log_shadow_prompt("#Other", "ChatLounge")
                )
                self.assertFalse(
                    should_log_shadow_prompt("#Borg", "OtherTest")
                )
                self.assertFalse(should_log_shadow_prompt(None, "ChatLounge"))

    def test_moderation_mode_uses_only_the_global_setting(self):
        setting = conf.supybot.plugins.Asyncio.moderationMode
        self.assertFalse(setting._channelValue)
        self.assertFalse(setting._networkValue)
        for mode in ("baseline", "shadow", "enforce"):
            with self.subTest(mode=mode), setting.context(mode):
                self.assertEqual(get_moderation_mode(), mode)
