# CrowBot fun actions and conversation setup

## Fun actions

The command handler now accepts these room-chat commands:

- `!slap <name>` or `!slapp <name>`
- `!thro <name>` or `!throw <name>`
- `!kick <name>`
- `!fun` to show the fun command list

Each action has 32 randomized chat-only variations, including special self-target responses. All users can run them. A three-second per-user cooldown prevents rapid repeats. Actions only send a chat line; `!kick` does not invoke room moderation or remove anyone. Each CommandHandler instance responds through its own connected room.

## AI conversation

CrowBot replies when a room member addresses it, for example:

- `CrowBot, what song should we play?`
- `@CrowBot: tell us a joke`
- `Crow, how is everyone doing?`

It does not answer unrelated messages. Replies use the OpenAI Responses API asynchronously, keep short per-user context in memory for the current run, and travel through the existing asynchronous IMVU reply signal. The conversation context is kept within the CommandHandler/room instance and is not written to disk.

AI chat is optional and requires an API key. Set these environment variables before launching CrowBot on the computer that runs the bot:

```powershell
$env:OPENAI_API_KEY = "your-project-api-key"
$env:CROWBOT_CHAT_MODEL = "gpt-4.1-mini"
python main.py
```

Use a project API key from OpenAI Platform. Keep it in your environment; do not paste it into source code or commit it. API usage may incur charges. Restart CrowBot after changing environment variables. Without the key, addressed messages get a short setup notice and the chat model is not called.
