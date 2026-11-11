"""Verified card ownership and recent display names in a room."""
import re
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class CardPlayer:
    account_username: str
    display_name: str
    customer_id: str = ""

    @property
    def key(self):
        if self.account_username:
            return "imvu-account:" + self.account_username.casefold()
        return "imvu-cid:" + self.customer_id

    def __str__(self):
        return self.display_name


class RoomCardPlayers:
    def __init__(self, clock=time.monotonic, ttl=300):
        self.clock = clock
        self.ttl = ttl
        self.recent = {}

    def observe(self, display_name, account_username, customer_id=""):
        display = str(display_name or "").strip()
        account = str(account_username or "").strip().lstrip("@")
        identity = str(customer_id or "").strip()
        if not re.fullmatch(r"[1-9][0-9]{0,14}", identity):
            identity = ""
        if not display or not (account or identity):
            return None
        player = CardPlayer(account, display, identity)
        self._expire()
        if account and identity:
            self.recent.pop("imvu-cid:" + identity, None)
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
