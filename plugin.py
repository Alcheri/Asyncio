###
# Asyncio ChatGPT Plugin for Limnoria (Production Final)
# - Per-user + per-channel memory
# - Thread-safe asyncio execution
# - Cooldowns (encapsulated)
# - Moderation (cached)
# - Registry-safe config handling
# - Reset command
# - IRC-safe chunked output (prevents apparent truncation)
# - Math mode: answers in no more than 6 lines
###

import supybot.log as log
from supybot import callbacks, conf
from supybot.commands import wrap

try:
    import asyncio
except ImportError as ie:
    raise Exception("Cannot import module: {}".format(ie))

import time
from pathlib import Path

from . import __version__ as PLUGIN_VERSION
from .config.runtime import (
    get_config,
    get_moderation_mode,
    should_log_shadow_prompt,
)
from .cooldown import CooldownManager
from .core.chat import execute_chat_with_input_moderation
from .core.limits import RequestLimiter
from .core.text import split_irc_reply_lines, summarize_for_log
from .services.audit_log import AuditLog
from .services.openai_client import ensure_openai_client, get_active_chat_model
from .state.memory import clear_context_history, make_context_key

# ----------------------------
# Global State
# ----------------------------
COOLDOWNS = CooldownManager()
REQUEST_LIMITER = RequestLimiter(max_concurrent=4)


# ----------------------------
# Limnoria Plugin Class
# ----------------------------
class Asyncio(callbacks.Plugin):
    """Async ChatGPT plugin with per-channel+per-user memory and math-friendly output."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._audit_log = None
        try:
            self._audit_log = AuditLog(Path(conf.supybot.directories.log()))
        except OSError:
            log.error("[Asyncio] Cannot open asyncio.log.")

    def die(self):
        if self._audit_log is not None:
            self._audit_log.close()
        super().die()

    @wrap(["text"])
    def chat(self, irc, msg, args, user_input):
        """<message> -- Chat with the AI (per-channel + per-user memory)."""

        network = getattr(irc, "network", None)
        channel = getattr(msg, "channel", None)
        context_key = make_context_key(msg, network=network)
        config = get_config()
        audit = self._audit_log.logger if self._audit_log is not None else None
        moderation_mode = get_moderation_mode()
        if audit is None and moderation_mode == "enforce":
            irc.reply(
                "Moderation is unavailable. Please check with a channel operator.",
                prefixNick=False,
            )
            return
        if audit is None:
            moderation_mode = "baseline"

        # ---- Pre-cooldown check (UX polish) ----
        now = time.time()
        msg_wait = COOLDOWNS.should_wait_message(
            context_key, now, config["cooldown"]
        )

        if msg_wait:
            irc.reply(msg_wait, prefixNick=False)
            return

        # Show processing only if we're actually proceeding
        try:
            ensure_openai_client()
        except ValueError:
            irc.reply(
                "OPENAI_API_KEY is not configured. Set it in your environment or .env file.",
                prefixNick=False,
            )
            return

        if not REQUEST_LIMITER.acquire():
            irc.reply(
                "Too many AI requests are already running. Please try again shortly.",
                prefixNick=False,
            )
            return

        try:
            irc.reply("Checking your message...", prefixNick=False)
            response = asyncio.run(
                asyncio.wait_for(
                    execute_chat_with_input_moderation(
                        user_input,
                        context_key=context_key,
                        config=config,
                        cooldown_manager=COOLDOWNS,
                        moderation_mode=moderation_mode,
                        audit=audit,
                        on_slow_generation=lambda: irc.reply(
                            "Generating a reply...", prefixNick=False
                        ),
                        log_shadow_prompt=(
                            moderation_mode == "shadow"
                            and should_log_shadow_prompt(channel, network)
                        ),
                    ),
                    timeout=config["api_timeout"],
                )
            )

            chunks = split_irc_reply_lines(
                response, chunk_size=config["irc_chunk"]
            )
            if not chunks:
                irc.reply("AI returned no response.", prefixNick=False)
            else:
                for chunk in chunks:
                    irc.reply(chunk, prefixNick=False)

            if config["debug"]:
                log.info(
                    "[Asyncio DEBUG] {}: {}".format(
                        context_key,
                        summarize_for_log(response),
                    )
                )

        except asyncio.TimeoutError:
            log.warning(
                "[Asyncio] AI request timed out for {}".format(context_key)
            )
            irc.reply(
                "The AI request timed out. Please try again shortly.",
                prefixNick=False,
            )
        except Exception as error:
            log.error(
                "[Asyncio] Exception in chat command: {}".format(error),
                exc_info=True,
            )
            irc.reply(
                "An unexpected error occurred. Check logs.", prefixNick=False
            )
        finally:
            REQUEST_LIMITER.release()

    def resetCommand(self, irc, msg, args):
        """Reset your conversation memory for this channel (or PM)."""
        context_key = make_context_key(
            msg, network=getattr(irc, "network", None)
        )

        clear_context_history(context_key)
        COOLDOWNS.clear(context_key)

        irc.reply(
            "Your conversation memory has been reset for this context.",
            prefixNick=False,
        )

    reset = wrap(resetCommand)  # pyright: ignore[reportAssignmentType]

    def chatversion(self, irc, msg, args) -> None:
        """takes no arguments

        Show the currently loaded Asyncio plugin version.
        """
        _ = (msg, args)
        active_model = get_active_chat_model()
        model_label = active_model if active_model else "not selected yet"
        irc.reply(
            f"Asyncio version: {PLUGIN_VERSION} | model: {model_label}",
            prefixNick=False,
        )

    chatversion = wrap(chatversion)  # pyright: ignore[reportAssignmentType]


Class = Asyncio

# vim:set shiftwidth=4 softtabstop=4 expandtab textwidth=79:
