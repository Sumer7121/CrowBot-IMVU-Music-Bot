"""Verified card ownership and recent display names in a room."""
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class CardPlayer:
    account_username: str
    display_name: str

    @property
    def key(self):
        return "imvu-account:" + self.account_username.casefold()

    def __str__(self):
        return self.display_name


class RoomCardPlayers:
    def __init__(self, clock=time.monotonic, ttl=300):
        self.clock = clock
        self.ttl = ttl
        self.recent = {}

    def observe(self, display_name, account_username):
        display = str(display_name or "").strip()
        account = str(account_username or "").strip().lstrip("@")
        if not display or not account:
            return None
        player = CardPlayer(account, display)
        self._expire()
        self.recent[player.key] = (player, self.clock())
        return player

    def find_display(self, display_name):
        query = str(display_name or "").strip().lstrip("@").casefold()
        self._expire()
        return [player for player, _ in self.recent.values()
                if player.display_name.lstrip("@").casefold() == query]

    def _expire(self):
        now = self.clock()
        for key, (_, last_seen) in list(self.recent.items()):
            if now - last_seen > self.ttl:
                del self.recent[key]
