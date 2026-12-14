from supybot import conf, registry

from .runtime import get_config

try:
    from supybot.i18n import PluginInternationalization

    _ = PluginInternationalization("Asyncio")
except Exception:

    def _(text):
        return text


def configure(advanced):
    # Limnoria convention: keep this even if unused for now.
    from supybot.questions import expect, anything, something, yn  # noqa: F401

    _ = advanced
    conf.registerPlugin("Asyncio", True)


Asyncio = conf.registerPlugin("Asyncio")


class ModerationMode(registry.OnlySomeStrings):
    validStrings = ("baseline", "shadow", "enforce")


conf.registerGlobalValue(
    Asyncio,
    "moderationMode",
    ModerationMode("baseline", _("Bot-wide moderation mode")),
)

conf.registerChannelValue(
    Asyncio,
    "shadowLogPrompts",
    registry.Boolean(False, _("Include chat prompts in the shadow audit log")),
    opSettable=False,
)


# ----------------------------
# Global Plugin Configuration
# ----------------------------
conf.registerGlobalValue(
    Asyncio,
    "maxUserTokens",
    registry.Integer(512, _("Maximum number of user input tokens")),
)

conf.registerGlobalValue(
    Asyncio,
    "cooldownSeconds",
    registry.Integer(5, _("Seconds between user messages")),
)

conf.registerGlobalValue(
    Asyncio,
    "botnick",
    registry.String("Assistant", _("Bot nickname")),
)

# OpenAI handles English dialects only:
# American / British / Australian / Canadian
conf.registerGlobalValue(
    Asyncio,
    "language",
    registry.String("British", _("Language preference")),
)

conf.registerGlobalValue(
    Asyncio,
    "debugMode",
    registry.Boolean(False, _("Enable debug logging")),
)

conf.registerGlobalValue(
    Asyncio,
    "ircChunkSize",
    registry.Integer(350, _("Max characters per IRC reply chunk")),
)

conf.registerGlobalValue(
    Asyncio,
    "apiTimeoutSeconds",
    registry.Integer(45, _("Maximum seconds to wait for an AI request")),
)


__all__ = ["configure", "get_config"]
