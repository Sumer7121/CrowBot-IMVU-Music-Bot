# CrowBot fun actions and personality setup

## Separate fun-actions menu

In room chat, type `!fun` for the dedicated menu:

- `!slap <name>` / `!slapp <name>`
- `!thro <name>` / `!throw <name>`
- `!kick <name>`
- `!oven <name>` / `!industrialoven <name>`
- `!smash <name>`, `!yeet <name>`, or `!bonk <name>`
- `!hug <name>` or `!highfive <name>`
- `!flirt <name>` or `!romance <name>`

Actions have randomized chat-only lines, missing-name prompts, self-target jokes, and a three-second per-user cooldown. The slap pool includes one dry-tub, unplugged industrial-toaster gag, and smash includes one cartoon industrial-oven bit. Physical gags do not touch IMVU controls or moderation. Names are accepted as free text exactly as typed; targets are not looked up in IMVU.

## Free local conversation and emotions

Conversation uses local Python response templates. It makes no web/API calls, needs no API key, and has no model usage charges.

CrowBot replies to direct address such as `CrowBot, how are you?`, `Hey CrowBot, flirt with me`, or `@CrowBot tell me a joke`. A plain mention of `bot` is ignored. It may occasionally join room banter after several messages and a cooldown, when it recognizes a greeting, music, laughter, a question, support, a win, or boredom cue. This is intentionally rate-limited.

The persona is cocky, quick-witted, and loyal, with a sweet side. It can become playfully annoyed for a short time when directly insulted, get flirty when the conversation turns romantic, and switch to supportive or happy responses based on the topic. Check the current state with `!mood`. Start clean romance roleplay with `!romance <name>`; scenes stay sweet and non-explicit.
