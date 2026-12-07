"""Free local conversational personality for CrowBot; makes no network calls."""
from __future__ import annotations

import random
import re
import time


class ConversationAssistant:
    """Room-local conversation engine with a playful emotional state."""

    # Only unmistakable direct address qualifies. A plain "bot" mention never does.
    DIRECT_ADDRESS = re.compile(
        r"^(?:hey\s+)?(?:@crowbot(?:\s+|[,!:?]\s*)|crowbot\s*[,!:?]\s*)(.*)$",
        re.IGNORECASE,
    )
    ROMANCE_STARTERS = [
        "🌙 CrowBot offers {name} a moonlit walk through the virtual city. 'I saved the best view for you. Your move.'",
        "🌹 CrowBot shows up with a rose and a confident grin. 'I had a smooth line ready, then you distracted me.'",
        "☕ CrowBot saves {name} the window seat. 'Coffee, good music, and your company. That's a solid evening.'",
        "🎡 CrowBot invites {name} to the virtual fair. 'I might lose at every game, but I'll make the date entertaining.'",
        "🎬 CrowBot sets up a cozy movie night and hands {name} the popcorn. 'You pick the movie; I'll pretend not to be nervous.'",
        "✨ CrowBot looks at {name} and says, 'You're my favorite plot twist today.'",
        "🎧 CrowBot offers {name} one earbud. 'I made you a playlist. It may or may not be full of songs that remind me of you.'",
        "🌆 CrowBot takes {name} to a rooftop with a city view. 'The skyline's great, but you are making it work overtime.'",
    ]

    def __init__(self, rng=None, clock=None):
        self.rng = rng or random
        self.clock = clock or time.monotonic
        self._last_direct_by_user = {}
        self._last_room_reply = 0.0
        self._messages_since_room_reply = 0
        self._last_reply_by_user = {}
        self._last_message = None
        self._mood = "chill"
        self._mood_until = 0.0
        self._mood_turns = 0
        self._flirt_lines = [
            "😏 You keep showing up in my thoughts, {name}. Rude, honestly.",
            "🌹 I had a smooth line ready, then you arrived and deleted my thoughts.",
            "✨ You're trouble, {name}. The fun kind. Don't let that go to your head.",
            "💌 My favorite notification is starting to look a lot like your name.",
            "🕶️ I flirt with confidence. The butterflies are a private matter.",
            "🎧 Pick the song; I'll bring the questionable dance moves.",
            "🫶 You're easy to talk to and dangerously hard not to like.",
            "🌙 If this were a romance scene, I'd save you the best view.",
        ]
        self._mad_lines = [
            "😤 Okay, that was uncalled for. I can take a joke, but bring a better one.",
            "🧊 Mood update: unimpressed. Try again with a little respect.",
            "😒 You got my attention. Congratulations; now use it wisely.",
            "⚡ I'm choosing peace. Barely. Apologize and we can reset.",
        ]

    @property
    def mood(self):
        if self.clock() < self._mood_until and self._mood_turns > 0:
            return self._mood
        return "chill"

    def mood_response(self, arguments=None, username="friend"):
        labels = {
            "mad": "😤 playfully annoyed, but cooling off",
            "flirty": "😏 confident with a soft spot",
            "happy": "✨ in a great mood",
            "supportive": "🫶 protective and listening",
            "chill": "😎 chill, alert, and ready with a comeback",
            "smug": "🕶️ feeling dangerously confident",
        }
        return f"CrowBot mood: {labels.get(self.mood, labels['chill'])}."

    def flirt(self, arguments, username="friend"):
        target = " ".join(str(part) for part in (arguments or [])).strip().lstrip("@")
        if not target:
            return "💌 Give me a name: !flirt <name>. I can be charming on command."
        self._set_mood("flirty", turns=3, seconds=90)
        return self.rng.choice(self._flirt_lines).format(name=target[:40])

    def romance(self, arguments, username="friend"):
        target = " ".join(str(part) for part in (arguments or [])).strip().lstrip("@")
        if not target:
            return "🌙 Give me a name: !romance <name> starts a sweet, non-explicit roleplay scene."
        self._set_mood("flirty", turns=3, seconds=120)
        return self.rng.choice(self.ROMANCE_STARTERS).format(name=target[:40])

    def _set_mood(self, mood, turns=2, seconds=60):
        self._mood = mood
        self._mood_turns = turns
        self._mood_until = self.clock() + seconds

    def handle_message(self, message, username="friend"):
        text = re.sub(r"\s+", " ", str(message or "")).strip()
        if not text:
            return None
        sender = str(username or "friend").strip() or "friend"
        key = sender.casefold()
        signature = (key, text.casefold())
        if signature == self._last_message:
            return None
        self._last_message = signature
        now = self.clock()
        match = self.DIRECT_ADDRESS.match(text)

        # Generic mentions of "bot" and unaddressed chatter are never direct triggers.
        if match:
            prompt = match.group(1).strip()
            if not prompt:
                return self.rng.choice([
                    f"😎 I'm here, {sender}. What's the play?",
                    f"👀 You called, {sender}? Make it interesting.",
                    f"🕶️ Present and looking excellent. What do you need?",
                ])
            previous = self._last_direct_by_user.get(key)
            if previous is not None and now - previous < 2.5:
                return None
            self._last_direct_by_user[key] = now
            return self._respond(prompt, sender)

        self._messages_since_room_reply += 1
        category = self._category(text)
        # Sparing room banter: clear hooks only, at least five human messages,
        # a 35-second room cooldown, and no trigger on the word "bot".
        if category not in {"greeting", "music", "laugh", "question", "support", "win", "bored", "flirt"}:
            return None
        if self._messages_since_room_reply < 5 or now - self._last_room_reply < 35:
            return None
        if self.rng.random() > 0.32:
            return None
        self._last_room_reply = now
        self._messages_since_room_reply = 0
        return self._respond(text, sender, category=category, direct=False)

    def _respond(self, text, sender, category=None, direct=True):
        category = category or self._category(text)
        now = self.clock()
        if category == "insult":
            self._set_mood("mad", turns=2, seconds=55)
            return self.rng.choice(self._mad_lines) + " (mood: 😤)"

        if category == "flirt":
            self._set_mood("flirty", turns=2, seconds=90)
        elif category in {"greeting", "laugh", "win", "thanks"}:
            self._set_mood("happy", turns=2, seconds=45)
        elif category == "support":
            self._set_mood("supportive", turns=2, seconds=60)
        elif self.mood == "mad":
            self._mood_turns -= 1
            if self._mood_turns <= 0 or now >= self._mood_until:
                self._mood = "chill"

        reply = self._compose(category, sender, text, direct)
        if self._mood_turns > 0:
            self._mood_turns -= 1
            if self._mood_turns <= 0:
                self._mood = "chill"
        return reply

    @staticmethod
    def _category(text):
        value = text.casefold()
        # This runs on text addressed to CrowBot; background criticism doesn't set anger.
        if re.search(r"\b(you suck|you are stupid|you're stupid|shut up|idiot|useless|annoying|trash|hate you)\b", value):
            return "insult"
        if re.search(r"\b(flirt|date me|cute|handsome|beautiful|love you|romance|sweetheart|crush)\b", value):
            return "flirt"
        if re.search(r"\b(thank you|thanks|appreciate you|you're the best|you are the best)\b", value):
            return "thanks"
        if re.search(r"\b(hi|hello|hey|morning|evening|good night|what'?s up)\b", value):
            return "greeting"
        if re.search(r"\b(sad|rough|bad day|tired|stressed|lonely|upset|miss you|miss her|miss him)\b", value):
            return "support"
        if re.search(r"\b(bored|nothing to do|anyone wanna|what should we do)\b", value):
            return "bored"
        if re.search(r"\b(song|music|playlist|sing|band|artist|listen)\b", value):
            return "music"
        if re.search(r"\b(lol|lmao|haha|😂|🤣|rofl|funny)\b", value):
            return "laugh"
        if re.search(r"\b(won|winner|win|won the|level up|we did it|let'?s go)\b", value):
            return "win"
        if "?" in value or re.search(r"\b(think|opinion|pick one|which one|any ideas)\b", value):
            return "question"
        return "general"

    def _compose(self, category, sender, text, direct):
        lines = {
            "greeting": [
                f"😎 {sender}, look who decided to bless the room. What's the vibe?",
                f"✨ Hey, {sender}. I was just about to make this room more interesting.",
                f"🕶️ {sender}! Good timing. I was running low on people with taste.",
            ],
            "music": [
                f"🎧 {sender}, now we're talking. Put on something with bass and a little trouble.",
                f"🎶 My vote, {sender}: a song that makes the room feel like a movie intro.",
                f"🎵 {sender}, music is the correct answer to at least 80% of life's problems.",
                "Give me a genre and a mood; I'll make a dangerously confident pick.",
            ],
            "laugh": [
                f"😂 {sender}, that laugh is contagious. I was trying to keep my mysterious image.",
                f"😏 Okay, {sender}, that got me. Don't tell anyone I laughed.",
                "The room's energy just improved. I accept payment in snacks.",
            ],
            "question": [
                f"🕶️ Hot take, {sender}: pick the option that makes the better story.",
                f"👀 I'm listening, {sender}. Give me the choices and I'll make a bold call.",
                "My official opinion: confidence first, details immediately after.",
                f"🔥 {sender}, I'm voting for the fun option. I'll defend this dramatically.",
            ],
            "support": [
                f"🫶 Hey, {sender}. You don't have to carry the whole day alone. Want a distraction or real talk?",
                f"🛡️ {sender}, rough moments don't get to define you. I'm in your corner.",
                "Come here, room's getting a supportive side-eye and a virtual blanket.",
            ],
            "bored": [
                f"🎮 {sender}, boredom has been challenged to a duel. Pick: music, a game, or chaos?",
                "We can fix bored. Someone choose a song and someone else bring a terrible joke.",
                f"😏 {sender}, I vote for a game. Loser has to admit my taste is excellent.",
            ],
            "win": [
                f"🏆 {sender}, that's what I'm talking about! Take the win; you earned the spotlight.",
                f"🚀 Let's go, {sender}! Main-character energy confirmed.",
                "A win is a win. Somebody cue the dramatic victory music.",
            ],
            "thanks": [
                f"🫶 Anytime, {sender}. I act tough, but I do have a soft spot.",
                f"😎 Don't mention it, {sender}. Actually, mention it whenever I need my ego fed.",
                "You're welcome. Being helpful is part of my dangerously charming brand.",
            ],
            "flirt": [
                f"😏 {sender}, careful. Keep talking like that and I might start saving you the best seat.",
                f"🌹 I was going to play it cool, {sender}. Then you showed up.",
                f"💌 {sender}, you're making this whole tough-personality thing difficult.",
            ],
            "general": [
                f"😎 I'm with you, {sender}. Keep going; this room was getting too quiet.",
                f"🕶️ {sender}, I have a strong opinion and absolutely no evidence. Want it?",
                "I'm listening. Say the word and I'll bring either a hot take or a terrible joke.",
                f"✨ {sender}, that has potential. Add one plot twist and I'm invested.",
            ],
        }
        if category == "flirt":
            return self.rng.choice(self._flirt_lines).format(name=sender)
        previous = self._last_reply_by_user.get(sender.casefold())
        options = [line for line in lines.get(category, lines["general"]) if line != previous]
        reply = self.rng.choice(options or lines.get(category, lines["general"]))
        self._last_reply_by_user[sender.casefold()] = reply
        return reply
