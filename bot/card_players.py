"""Display names used for cards and recent room participants."""
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class CardPlayer:
    display_name: str

    @property
    def key(self):
        return self.display_name.casefold()

    def __str__(self):
        return self.display_name


class RoomCardPlayers:
    def __init__(self, clock=time.monotonic, ttl=300):
        self.clock = clock
        self.ttl = ttl
        self.recent = {}

    def observe(self, display_name):
        display = str(display_name or "").strip()
        if not display:
            return None
        player = CardPlayer(display)
        self._expire()
        self.recent[player.key] = (player, self.clock())
        return player

    def find_display(self, display_name):
        query = str(display_name or "").strip().removeprefix("@").casefold()
        self._expire()
        match = self.recent.get(query)
        return match[0] if match else None

    def _expire(self):
        now = self.clock()
        for key, (_, last_seen) in list(self.recent.items()):
            if now - last_seen > self.ttl:
                del self.recent[key]
