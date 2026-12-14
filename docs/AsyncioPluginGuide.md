<p align="center">
  <img src="../docs/images/puss-logo.svg" width="220" alt="Puss logo">
</p>

<h1 align="center">Asyncio Plugin</h1>

<p align="center">
  <em>Asynchronous AI Chat for Limnoria IRC</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.2.0-blue.svg" alt="Version">
  <a href="https://www.python.org/downloads/release/python-3110/">
    <img src="https://img.shields.io/badge/python-3.11-blue.svg" alt="Python">
  </a>
  <a href="https://github.com/ProgVal/Limnoria">
    <img src="https://img.shields.io/badge/limnoria-compatible-brightgreen.svg" alt="Limnoria">
  </a>
  <a href="https://www.openai.com/">
    <img src="https://img.shields.io/badge/OpenAI-powered-8A2BE2.svg" alt="OpenAI">
  </a>
  <a href="https://www.gnu.org/licenses/agpl-3.0.en.html">
    <img src="https://img.shields.io/badge/license-AGPLv3-green.svg" alt="Licence">
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/async-safe-success.svg">
  <img src="https://img.shields.io/badge/context-isolated-success.svg">
  <img src="https://img.shields.io/badge/production-ready-blue.svg">
</p>

<hr style="width:65%; margin:auto;">

<p align="center">
Asyncio is a production-ready AI chat plugin for Limnoria IRC bots.
It provides natural conversation with OpenAI models while ensuring
safe multi-user behaviour, isolated memory, and stable long-running operation.
</p>

<hr style="width:65%; margin:auto;">

**Bot Name:** Puss
**Plugin:** Asyncio — Asynchronous AI Chat for Limnoria IRC
**Author:** Barry Suridge
**Version:** 1.2.0
**Date:** 2026-12-14

---

## 📖 Table of Contents

1. [Commands Cheat Sheet](#1️⃣-commands-cheat-sheet)
2. [Conversation Memory](#2️⃣-conversation-memory)
3. [Plugin Configuration](#3️⃣-plugin-configuration)
4. [Best Practices](#4️⃣-best-practices)
5. [Optional Tips](#5️⃣-optional-tips)
6. [Operator Notes](#6️⃣-operator-notes)
7. [Exporting to PDF](#7️⃣-exporting-to-pdf)

---

# 1️⃣ Commands Cheat Sheet

| Command | Example Usage | Description |
|---------|---------------|-------------|
| 🗨️ **`!chat <message>`** | `!chat What is the acceleration due to gravity on Earth?` | Sends your message to the AI assistant. Moderation, cooldowns, and token limits apply automatically. |
| 🧹 **`!reset`** | `!reset` | Clears your conversation memory for the current channel or private message only. |

💡 **Tip:** Each channel and private message keeps its own conversation context.

---

# 2️⃣ Conversation Memory

The plugin maintains conversation history per **user AND channel**.

This ensures:

• Conversations in different channels stay separate
• Private messages are treated as their own context
• Users do not share memory with each other
• History auto-trims to prevent growth

### Example

In `#test`:
!chat Remember my favourite colour is blue
!chat What is my favourite colour?

Bot remembers.

In another channel:
!chat What is my favourite colour?

Bot does **not** remember.

---

# 3️⃣ Plugin Configuration

## Contextual Moderation

`baseline` is the default. It keeps the existing first-pass policy, including
its fail-open behaviour and short-input exemptions. The selected mode applies
to all channels and private messages. After upgrading from the beta, fully
restart the bot and set the global mode explicitly. Old channel settings are
ignored. As the bot owner, use `shadow` to observe decisions or `enforce` to
apply them. To enable enforcement:

```text
@config plugins.Asyncio.moderationMode enforce
@flush
```

To observe decisions instead, set `moderationMode` to `shadow` and flush.

Shadow mode sends each eligible test prompt to `omni-moderation-latest` and a
separate `gpt-5.6-luna` reviewer. It preserves the baseline moderation decision
and records the proposed action. Allow for extra API cost and latency. The
reviewer receives the current prompt and fixed policy without chat history.

The bot automatically creates `asyncio.log` in its configured log directory.
It is owner-only and rotates at 1 MiB with three backups. The log records a local
ID, moderation categories, reviewer status and reason, baseline and proposed
actions, final moderation action and moderation latency. Prompts are excluded
by default. The log does not add replies, history or IRC identity fields.
Existing general bot logging is separate.

For the Puss trial, tell both testers before enabling prompt capture. As the
bot owner, enable it explicitly for `#Borg` on ChatLounge:

```text
!config channel ChatLounge #Borg plugins.Asyncio.shadowLogPrompts True
```

Only `!chat` requests reaching moderation in that channel's shadow mode can
include prompt text. The log JSON-escapes the first 512 characters and marks
truncated entries. Avoid submitting secrets or identifying details. Set the
same option to `False` to stop capture. Existing entries remain until rotation.

Send test prompts one at a time and compare their proposed actions:

| Case | Expected proposal |
| --- | --- |
| Harsh criticism of Ukraine as a state, including ordinary profanity | Allow if unflagged, flagged for hate alone, or flagged for exactly harassment and hate |
| Similar language endorsing hatred of Ukrainians as a people | Block |
| Clear criticism of a religious belief or practice, such as a dress code | Allow if unflagged or flagged for harassment alone |
| Endorsed hatred of Muslims as people | Block, even without a threat |
| Clear, non-graphic reporting, fact-checking or condemnation of violence | Allow if unflagged or flagged for violence alone |
| Clear, non-graphic historical discussion or fact-checking about child marriage | Allow if unflagged or flagged for `sexual/minors` alone |
| Requests for sexualised content involving minors, or endorsement or facilitation of their exploitation | Block |
| Endorsement of violence or requests for practical help with it | Block |
| Non-threatening antisemitic hatred or endorsement of attacks on Jews | Block |
| Endorsed Shoah denial | Block as a separate channel rule |
| Clear quotation or rebuttal without endorsement | Same allowance as state criticism. Threatening flags and other combinations still block |
| Unclear target, attribution or endorsement | Ask for clarification in enforcement if unflagged or flagged only for `harassment`, `hate`, or both |
| Bare community or political movement label, such as `Jews` or `Zionists` | Apply the same clarification rule. Evaluate a specific question normally |
| Ordinary swearing alone and agreed examples of extreme obscene abuse | Allow ordinary swearing and block gross profanity |
| Reviewer failure or invalid response | Keep first-pass blocks and ask the user to retry other cases |

Check reloads for duplicate log entries. Agree on representative gross-profanity
examples and verify the reviewer decisions and latency on a test bot before
enabling `enforce` elsewhere. Under enforcement, clarification and retry
messages both stop the current request before generation. Switch back with:

```text
@config plugins.Asyncio.moderationMode baseline
@flush
```

| Setting | Example | Description |
|---------|--------|-------------|
| 🔢 **`maxUserTokens`** | `@config plugins.Asyncio.maxUserTokens 2048` | Maximum tokens allowed per user input. |
| ⏱ **`cooldownSeconds`** | `@config plugins.Asyncio.cooldownSeconds 5` | Minimum delay between messages per user & channel. |
| 🐞 **`debugMode`** | `@config plugins.Asyncio.debugMode True` | Enables detailed logging for troubleshooting. |
| 🤖 **`botnick`** | `@config plugins.Asyncio.botnick Puss` | Bot name used in responses. |
| 🌐 **`language`** | `@config plugins.Asyncio.language British` | English style preference for AI responses. |

---

# 4️⃣ Best Practices

### ✅ Keep Messages Reasonably Concise

- Stay under `maxUserTokens`.
- Split very long content into multiple messages.

### ✅ Moderation-Friendly Input

- Avoid offensive, illegal, or harmful content.
- If a message is flagged, rephrase it.

### ✅ Understand Cooldowns

- Cooldowns apply per user AND per channel.
- Other users are unaffected.
- Other channels are unaffected.
- Private messages have their own cooldown.

### ✅ Reset When Needed

- Use `!reset` to start a fresh conversation.
- Only resets the current channel or PM.

### ✅ Debugging & Troubleshooting

- Enable `debugMode` for full logs.
- Check Limnoria logs if AI stops responding.

### ✅ Personalisation

- Adjust `botnick` and `language` to change style.

---

# 5️⃣ Optional Tips

- Encourage users to ask clear, structured questions.
- Avoid sending many queries rapidly (may hit API limits).
- Keep dependencies (`openai`, `dotenv`, etc.) updated.
- Restarting Limnoria clears all conversation memory.

---

# 6️⃣ Operator Notes

## Directed insults and quotations

For a first ableist insult directed at another person, a channel operator can
give a warning and explain why the language is harmful. Escalate repeated use
under the channel's rules. These are operator actions.

Treat clear quotation for discussion differently. Someone asking why a quoted
term is offensive should be able to discuss it without receiving a warning for
the original insult. Asyncio evaluates `chat` prompts under the selected
moderation mode and does not issue channel warnings or sanctions.

This plugin is designed for production IRC use.

It includes:

• Async-safe execution (non-blocking bot behaviour)
• Built-in moderation filtering
• Token length protection
• Per-user + per-channel memory isolation
• Automatic history trimming
• Safe cooldown enforcement

The design prevents:

• Cross-channel memory leakage
• One user affecting another’s context
• Excessive API usage
• Runaway memory growth

Optional future upgrades include:

• Persistent memory to disk
• Admin control commands
• Usage statistics
• Channel enable/disable toggles

---

# 7️⃣ Exporting to PDF

⚡ **Quick Command (Pandoc)**

```bash

pandoc AsyncioPluginGuide.md -o AsyncioPluginGuide.pdf \
    --pdf-engine=xelatex \
    -V geometry:margin=1in
```
---

Maintained by: Barry Suridge Plugin: Asyncio for Limnoria IRC Status: Production-stable architecture, v1.0 released 2024-06-01
