# CrowBot fun actions and local chat

## Fun-actions menu

Use `!fun` (or `!actions`) to show the dedicated chat-actions menu:

- `!slap <name>` / `!slapp <name>`
- `!thro <name>` / `!throw <name>`
- `!kick <name>`
- `!oven <name>` / `!industrialoven <name>`
- `!smash <name>`, `!yeet <name>`, or `!bonk <name>`
- `!hug <name>` or `!highfive <name>`
- `!flirt <name>` or `!romance <name>`
- `!mood`

Action targets are free text from the command, not resolved against IMVU usernames. For example, `!slap oxy` uses `oxy` as typed. The slap pool has one dry-tub, unplugged industrial-toaster gag; the smash pool includes an industrial-oven cartoon gag. Physical actions only post playful chat text and never invoke moderation or room controls.

## Local conversation

CrowBot responds to direct messages such as `CrowBot, tell me a joke` or `@CrowBot what song should we play?`. A plain mention of “bot” does not trigger a reply. It can also join room banter periodically when AI Personality is enabled in Settings.

The local Ollama integration sends requests only to a localhost endpoint (default `http://127.0.0.1:11434`). Turn on **Local AI** and **AI Personality** in Settings and install a local Ollama model to get natural replies. This does not use OpenAI or a paid API. Without a local model, CrowBot still has its built-in mention replies and fun actions.

The persona is cocky, quick-witted, and loyal, with a sweet side. It can react as briefly annoyed when directly insulted, flirty when romance comes up, supportive around difficult topics, and cheerful around wins or thanks. Romance roleplay is light and non-explicit. `!mood` shows the current mood.
