"""Playful, chat-only actions for CrowBot.

No IMVU moderation or room-management APIs are called from this module.
"""
from __future__ import annotations

import random
import time


class FunActions:
    """Room-local, public chat actions with per-user cooldowns."""

    COOLDOWN_SECONDS = 3.0

    SLAPS = [
        "👋 Slaps {target} with a slippery fish 🐟!",
        "👋 Slaps {target} with a cast-iron skillet 🍳!",
        "👋 Slaps {target} with a soft pillow ☁️!",
        "👋 Slaps {target} with a wet sock 🧦!",
        "👋 Slaps {target} with a giant tortilla 🌮!",
        "📰 Bonks {target} with a rolled-up newspaper!",
        "🧽 Gives {target} a gentle sponge bop!",
        "🍕 Slaps {target} with a cheesy pizza slice!",
        "🪭 Fans {target} dramatically with a giant hand fan!",
        "🧤 Smacks {target} with an oversized oven mitt!",
        "🥖 Taps {target} with a baguette of justice!",
        "🧻 Whips {target} with a roll of toilet paper!",
        "🪶 Delivers the softest feather slap to {target}!",
        "🎏 Whacks {target} with a floppy pool noodle!",
        "🥞 Flips a pancake onto {target}'s face!",
        "🧼 Gives {target} a soapy slap and a squeaky-clean stare!",
        "🪴 Gently bonks {target} with a tiny potted plant!",
        "🥨 Slaps {target} with a giant pretzel!",
        "🧸 Sends a teddy bear flying into {target}!",
        "🧢 Flicks {target} with a spring-loaded cap!",
        "🪇 Shakes a maraca right beside {target}'s ear!",
        "🧹 Boops {target} with the soft end of a broom!",
        "🍩 Bonks {target} with a powdered donut!",
        "🧊 Delivers a chilly foam-finger slap to {target}!",
        "🧺 Tosses a fluffy laundry basket at {target}!",
        "🥬 Slaps {target} with a dramatic leaf of lettuce!",
        "🪥 Challenges {target} with a toothbrush duel!",
        "🧯 Sprays {target} with a harmless burst of party foam!",
        "🛟 Boops {target} with an inflatable pool ring!",
        "🎂 Plants a cream-covered pie on {target}!",
        "🧻 Gives {target} a ceremonial tissue-paper smack!",
        "🪀 The yo-yo bounces back and bonks {target}!",
    ]
    SELF_SLAPS = [
        "👋 {sender} tries to slap themself, misses, and high-fives the air!",
        "🐟 {sender} slaps themself with a fish. The fish wins.",
        "☁️ {sender} gives themself a pillow tap and calls it self-care.",
        "🥖 {sender} baguette-bonks themself. The bakery is proud.",
    ]

    THROWS = [
        "💥 Throws an entire microwave at {target} (cartoon physics only)!",
        "🪑 Launches a gaming chair at {target}!",
        "🧊 Throws a refrigerator at {target}!",
        "🩴 Throws a flying slipper at {target} with perfect accuracy!",
        "🦝 Tosses an angry raccoon toward {target}!",
        "🍉 Launches a watermelon at {target}!",
        "🛋️ Hurls a couch cushion at {target}!",
        "🧀 Lobs a giant cheese wheel at {target}!",
        "🪣 Sends a bucket of imaginary confetti toward {target}!",
        "🛟 Throws a giant pool float at {target}!",
        "🎃 Launches a pumpkin toward {target}!",
        "🥐 Frisbees a croissant at {target}!",
        "🧸 Sends a teddy bear on a dramatic flight to {target}!",
        "🪇 Tosses a maraca that rattles all the way to {target}!",
        "🧹 Throws a broom into a perfect spin toward {target}!",
        "🧻 Launches a toilet-paper roll at {target}!",
        "🪴 Lobs a tiny potted cactus (safely padded) at {target}!",
        "🧺 Tosses a laundry basket full of socks at {target}!",
        "🥞 Flips a stack of pancakes toward {target}!",
        "🧽 Hurls a giant squeaky sponge at {target}!",
        "🎈 Sends a balloon bouquet drifting toward {target}!",
        "🛒 Launches a runaway shopping cart full of pillows at {target}!",
        "🎤 Throws a microphone at {target} for their surprise solo!",
        "🪩 Sends a disco ball rolling dramatically toward {target}!",
        "🥨 Launches a pretzel the size of a tire at {target}!",
        "🧢 Throws a cap that lands perfectly on {target}'s head!",
        "📦 Ships a mystery box directly to {target}!",
        "🪶 Tosses a feather at {target}; it lands with epic sound effects!",
        "🛏️ Sends a whole mattress floating toward {target}!",
        "🦆 Releases a squadron of rubber ducks toward {target}!",
        "🥁 Rolls a drum kit toward {target} for a surprise entrance!",
        "🧁 Catapults a cupcake toward {target}—sprinkles everywhere!",
    ]
    SELF_THROWS = [
        "📦 {sender} throws a box at themself. It contains another box. Classic.",
        "🦝 {sender} throws a raccoon at themself; it files a complaint.",
        "🍉 {sender} launches a watermelon upward and immediately regrets the trajectory.",
        "🎈 {sender} throws a balloon at themself. It floats away with the victory.",
    ]

    KICKS = [
        "🦵 Kicks {target} into another dimension!",
        "🚀 Kicks {target} straight into outer space!",
        "🥾 Kicks {target} across the room (in the imaginary action scene)!",
        "⚽ Kicks {target} like a football!",
        "🌙 Kicks {target} all the way to the moon!",
        "🛼 Gives {target} a cartoon kick that sends them rolling away!",
        "🍑 Delivers a gentle boot-shaped boop to {target}!",
        "🌀 Kicks {target} through a swirling cartoon portal!",
        "🧭 Kicks {target} so far they need a new map!",
        "☄️ Kicks {target} into a dramatic slow-motion orbit!",
        "🏰 Kicks {target} over the castle drawbridge!",
        "🛸 Kicks {target} onto a passing UFO (they wave goodbye)!",
        "🪂 Kicks {target} into a perfectly safe parachute landing!",
        "🎳 Bowls {target} down the lane like a human bowling ball!",
        "🧳 Kicks {target} into a suitcase marked 'vacation'!",
        "🌈 Kicks {target} over the rainbow and into a pillow pile!",
        "🛟 Kicks {target} gently onto a giant inflatable float!",
        "🛏️ Kicks {target} onto the world's softest bed!",
        "🧦 Gives {target} a sock-powered rocket launch!",
        "🚪 Kicks {target} through a door labeled 'dramatic exit'!",
        "🎢 Kicks {target} onto a roller-coaster ride!",
        "🌪️ Spins {target} away in a tiny cartoon tornado!",
        "🛷 Kicks {target} onto a sled headed for a snowbank!",
        "🧸 Kicks {target} into a mountain of plushies!",
        "🏖️ Kicks {target} directly onto a beach towel!",
        "📦 Kicks {target} into a shipping box marked 'return to sender'!",
        "🥁 Kicks {target} offstage with a cymbal crash!",
        "🪐 Kicks {target} into a gentle orbit around Saturn!",
        "🐸 Gives {target} a frog-powered bounce into the sky!",
        "🛝 Kicks {target} onto the longest slide in the universe!",
        "🎈 Kicks {target} so gently that a balloon carries them away!",
        "🧁 Kicks {target} into a frosting-soft landing!",
    ]
    SELF_KICKS = [
        "🦵 {sender} tries to kick themself, spins around, and applauds the choreography!",
        "🌙 {sender} kicks themself toward the moon but only reaches the couch.",
        "🛏️ {sender} gives themself a gentle kick straight into a pillow pile!",
        "🌀 {sender} kicks themself into a tiny loop and returns to the exact same spot.",
    ]

    HELP = (
        "🎭 Fun actions: !slap <name> / !slapp <name>, "
        "!thro <name> / !throw <name>, !kick <name>. "
        "Everyone can play; each user has a 3-second cooldown."
    )

    def __init__(self, rng=None, clock=None):
        self.rng = rng or random
        self.clock = clock or time.monotonic
        self._last_action_by_user = {}

    @staticmethod
    def _sender_key(sender):
        return str(sender or "").strip().casefold()

    @staticmethod
    def _target(arguments):
        target = " ".join(str(part) for part in (arguments or [])).strip()
        target = target.removeprefix("@").strip()
        return target[:48]

    def _act(self, arguments, sender, responses, self_responses, usage):
        target = self._target(arguments)
        if not target:
            return f"🎭 Enter a name. Usage: {usage}"

        key = self._sender_key(sender)
        now = self.clock()
        previous = self._last_action_by_user.get(key)
        if previous is not None:
            remaining = self.COOLDOWN_SECONDS - (now - previous)
            if remaining > 0:
                return f"⏳ Give it {remaining:.1f}s before your next fun action."

        # Charge only valid, non-spam attempts; the action stays room chat only.
        self._last_action_by_user[key] = now
        sender_name = str(sender or "Someone").strip() or "Someone"
        if target.casefold().lstrip("@") in {
            key, "me", "myself", "yourself"
        }:
            return self.rng.choice(self_responses).format(sender=sender_name)
        return self.rng.choice(responses).format(target=target)

    def slap(self, arguments, sender):
        return self._act(
            arguments, sender, self.SLAPS, self.SELF_SLAPS,
            "!slap <name>",
        )

    def throw(self, arguments, sender):
        return self._act(
            arguments, sender, self.THROWS, self.SELF_THROWS,
            "!throw <name>",
        )

    def kick(self, arguments, sender):
        return self._act(
            arguments, sender, self.KICKS, self.SELF_KICKS,
            "!kick <name>",
        )

    def help(self, arguments, sender):
        return self.HELP
