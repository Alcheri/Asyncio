<!-- An asynchronous OpenAI plugin for Limnoria. -->

<p align="center">
  <img src="docs/images/puss-logo.svg" width="220" alt="Puss logo">
</p>

<h1 align="center">Asyncio ChatGPT Plugin for Limnoria</h1>

<p align="center">
  <em>Asynchronous AI Chat for Limnoria IRC</em>
</p>

<div align="center">

<!-- README_HEADER:start -->
[![Latest Release][latest-release-badge]][latest-release-link]
[![Tests][tests-badge]][tests-link]
[![Lint][lint-badge]][lint-link]
[![CodeQL][codeql-badge]][codeql-link]
[![Python][python-badge]][python-link]
[![Code style: Black][black-badge]][black-link]
[![Limnoria][limnoria-badge]][limnoria-link]
[![Licence: AGPLv3][licence-badge]][licence-link]
<!-- README_HEADER:end -->

[![Download Latest Release][download-badge]][latest-release-link]

</div>

<hr style="width:65%; margin:auto;">

<p align="center">
  Asyncio is a production-ready AI chat plugin for Limnoria IRC bots.<br>
  It provides safe multi-user behaviour with per-channel memory isolation,<br>
  moderation, cooldowns, and a math mode that answers in ≤ 6 lines.
</p>

<div align="center">

[Manual](docs/AsyncioPluginGuide.md) •
[Roadmap](docs/ROADMAP.md) •
[Changelog](docs/CHANGELOG.md) •
[Developer Notes](docs/DEVELOPER_NOTES.md) •
[Architecture](docs/architecture.md) •
[Moderation Model Notes](docs/omni-moderation-latest.md)

</div>

<hr style="width:65%; margin:auto;">

## Overview

Asyncio brings modern asynchronous AI chat to Limnoria. It supports natural conversation, math queries, multi-user concurrency, and safe behaviour across channels. The plugin is designed for reliability, clarity, and minimal configuration.

## Prerequisites

Before installing, ensure you have:

- A valid OpenAI account — [OpenAI Platform]( https://platform.openai.com)
- A newly generated API key
- Awareness of OpenAI pricing and usage terms
- A `.env` file in your bot’s root directory (`~/runbot`) containing:

```plaintext
OPENAI_API_KEY="your_api_key_here"
```
Python requirements:

* `Python 3.10+`
* `openai`
* `python-dotenv`

# Installation

Navigate to your Limnoria plugin directory (usually ~/runbot/plugins) and clone the repository:

`git clone https://github.com/Alcheri/Asyncio.git`

Install the plugin’s dependencies:

`pip install --upgrade -r requirements.txt`

Load the plugin into your bot:

`/msg yourbot load Asyncio`

Configuration

The plugin exposes several settings through Limnoria’s configuration system:

* `supybot.plugins.Asyncio.botnick` — the bot’s speaking name\
_Default_: "Assistant"

* `supybot.plugins.Asyncio.language` — response dialect\
_Options_: American, Australian, British, Canadian\
_Default_: British

* `supybot.plugins.Asyncio.moderationMode` selects `baseline` (default),
  `shadow` or `enforce` for all channels and private messages. See the
  [moderation setup guide](docs/AsyncioPluginGuide.md#contextual-moderation)
  for commands and audit logging.

OpenAI model fallback

* Chat uses an automatic fallback chain to reduce breakage if a model is retired.
* Default order: `gpt-5.6-luna`, `gpt-5.6-terra`, `gpt-5.6-sol`, `gpt-5.5`
* You can override this order with an environment variable:

```plaintext
OPENAI_CHAT_MODELS="gpt-5.6-luna,gpt-5.6-terra,gpt-5.6-sol,gpt-5.5"
```

The plugin will try models left-to-right and switch to the first available one.

Usage Examples

Asyncio says `Checking your message...` first. If reply generation is still
running three seconds after it starts, Asyncio adds `Generating a reply...`.

```plaintext
@chat good morning
Puss Checking your message...
Puss Good morning, SomeNick! How can I help you today?

@chat Tell me a joke
Puss Checking your message...
Puss Sure thing! Why did the kangaroo cross the road?
Puss Because it was the chicken’s day off! 🦘😄

@chat What is 3 ** 3?
Puss Checking your message...
Puss 3 ** 3 means 3 raised to the power of 3.
Puss 3 * 3 * 3 = 27
Puss Final answer: 27
```

Solving word problems

```plaintext
@chat A farm has chickens and cows. There are 50 heads and 130 legs. How many of each?

Puss Checking your message...
Puss Generating a reply...
Puss Let the number of chickens be C and cows be W.
Puss C + W = 50
Puss 2C + 4W = 130
Puss Solving gives C = 35 and W = 15.
Puss Final answer: 35 chickens and 15 cows.
```

The plugin handles arithmetic, algebra, and natural-language math queries, always returning concise, readable answers.

Notes

* `asyncio` provides the asynchronous event loop used for concurrent chat handling.
* `openai` is the official Python client for the OpenAI API.
* `python-dotenv` securely loads environment variables from `.env`.

<br><br>

<p align="center">Copyright © MMXXVI, Barry Suridge</p>

## Python Source Header Policy

- In Python 3 files, do not add `# -*- coding: utf-8 -*-` unless a non-default source encoding is required.
- Use `#!/usr/bin/env python3` only for executable scripts, not import-only modules.

<!-- Badge reference definitions -->
[latest-release-badge]: https://img.shields.io/github/v/release/Alcheri/Asyncio?sort=semver
[latest-release-link]: https://github.com/Alcheri/Asyncio/releases/latest

[tests-badge]: https://github.com/Alcheri/Asyncio/actions/workflows/tests.yml/badge.svg
[tests-link]: https://github.com/Alcheri/Asyncio/actions/workflows/tests.yml

[lint-badge]: https://github.com/Alcheri/Asyncio/actions/workflows/lint.yml/badge.svg
[lint-link]: https://github.com/Alcheri/Asyncio/actions/workflows/lint.yml

[codeql-badge]: https://github.com/Alcheri/Asyncio/actions/workflows/codeql.yml/badge.svg
[codeql-link]: https://github.com/Alcheri/Asyncio/security/code-scanning

[python-badge]: https://img.shields.io/badge/python-3.11-blue.svg
[python-link]: https://www.python.org/downloads/release/python-3110/

[black-badge]: https://img.shields.io/badge/code%20style-black-black
[black-link]: https://github.com/psf/black

[limnoria-badge]: https://img.shields.io/badge/limnoria-compatible-brightgreen.svg
[limnoria-link]: https://github.com/ProgVal/Limnoria

[licence-badge]: https://img.shields.io/badge/License-AGPLv3-blue.svg
[licence-link]: https://www.gnu.org/licenses/agpl-3.0.en.html

[download-badge]: https://img.shields.io/badge/Download-Latest%20Release-brightgreen?style=for-the-badge
