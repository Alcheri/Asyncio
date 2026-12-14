# Asyncio Moderation: `omni-moderation-latest`

Asyncio applies a first pass in `services/moderation.py` and uses the contextual
reviewer in `services/contextual_review.py` in shadow and enforcement modes.

## Purpose

The plugin moderates user input before sending it to chat completions.  
Goals:

- reduce unsafe prompt content reaching the chat model
- keep IRC interaction responsive
- handle moderation service failures according to the selected mode

## Where Moderation Runs

Moderation is executed in `execute_chat_with_input_moderation(...)` after cooldown and token checks, but before chat generation.

Current order:

1. Cooldown gate
2. Token-length gate
3. First-pass moderation (`omni-moderation-latest`)
4. Contextual review (`gpt-5.6-luna`) in shadow or enforcement mode
5. Chat completion request if the final action is `allow`

If the final action is `block`, the request stops and the user gets:

`I'm sorry, but your input has been flagged as inappropriate.`

## Model and API Call

The plugin calls:

```python
openai_client.moderations.create(
    model="omni-moderation-latest",
    input=text
)
```

The first-pass flag determines the baseline action. In enforcement, Asyncio
combines flagged categories with the contextual verdict. Some flags can be
cleared only by a matching contextual verdict.

## Async + Caching Strategy

Moderation is wrapped in a synchronous helper and executed with:

`asyncio.to_thread(...)`

This keeps the plugin responsive and avoids blocking command handling.

A local LRU cache is applied:

`@lru_cache(maxsize=512)`

Implications:

- repeated identical inputs are fast (cache hit)
- reduced moderation API traffic for duplicates
- cache lives in-process (clears on bot restart)

## Retry and Failure Behaviour

`_check_first_pass(...)` makes up to three attempts on rate-limit responses,
using exponential backoff with jitter.

Baseline treats a failed first pass as unflagged. Shadow logs the contextual
proposal while applying the baseline action. Enforcement preserves blocks and
asks the user to retry when the checks cannot clear the request. Ambiguous
prompts eligible for clarification are held before generation.

## Inputs Skipped From Moderation

Baseline skips the first pass when the trimmed input is:

- empty/whitespace
- starts with `!`
- shorter than 5 characters

Shadow and enforcement also check non-empty prompts starting with `!` and
prompts shorter than five characters. Shadow preserves the baseline exemption
when deciding the final action.

## Operational Notes

- Moderation decisions are based on the input message only.
- Conversation history is not separately moderated in this layer.
- `asyncio.log` records a local ID, flagged categories, reviewer status and
  reason, baseline and proposed decisions, final action and latency.
- Prompt text is excluded by default. Capture can be enabled for an explicit
  network and channel while shadow mode is active. This does not affect the
  bot-wide `moderationMode` setting.
- See the [operator guide](AsyncioPluginGuide.md#contextual-moderation) for
  configuration commands and example decisions.
