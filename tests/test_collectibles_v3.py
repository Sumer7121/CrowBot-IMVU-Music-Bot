"""Card catalog, display, and collection checks."""
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

from bot.collectibles import CATALOG, CATALOG_BY_ID, THEMED_COLLECTIONS, CollectibleDrops


class CardCatalogTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.drops = CollectibleDrops(Path(directory) / "cards.sqlite", rng=random.Random(7))

    def test_existing_card_ids_and_themed_ids_are_unique(self):
        self.assertEqual(len(CATALOG), len(CATALOG_BY_ID))
        self.assertEqual(len(CATALOG), len({card[1].casefold() for card in CATALOG}))
        self.assertEqual([card[4] for card in CATALOG[:1012]],
                         [f"B{number:04d}" for number in range(1, 1013)])
        for collection, (_, entries) in THEMED_COLLECTIONS.items():
            for card_id, name, tier in entries:
                card = self.drops.lookup_card(card_id)
                self.assertEqual((card[1], card[3], card[8]), (name, tier, collection))

    def test_themed_drops_can_be_caught_and_filtered(self):
        caught = {}
        for collection in THEMED_COLLECTIONS:
            message = self.drops.spawn(species=collection, tier="rare")
            card = self.drops.active["card"]
            self.assertEqual(card[3], "rare")
            self.assertEqual(card[8], collection)
            label = f"{card[4]} · {card[1]} · ★★★"
            self.assertEqual(message.splitlines()[0], label)
            self.assertIn(label, self.drops.catch("Alice"))
            caught[collection] = label
        for collection, label in caught.items():
            listing = self.drops.collection("Alice", collection=collection)
            self.assertIn(f"{label} x1", listing)
            for other in set(caught) - {collection}:
                self.assertNotIn(caught[other], listing)

    def test_exact_tier_ticket_can_steal_a_themed_card_by_number(self):
        self.assertEqual(self.drops.render_ticket("steal", "legendary"), "Steal Ticket · ★★★★★")
        with sqlite3.connect(self.drops.database_path) as db:
            db.execute("INSERT INTO collections VALUES (?, ?, ?)", ("alice", "Moana", 1))
            db.execute("INSERT INTO ticket_inventory VALUES (?, ?, ?, ?)",
                       ("bob", "steal", "legendary", 1))
        self.assertIn("Moana", self.drops.steal_card("Bob", "Alice", "1112"))
        self.assertIn("B1112 · Moana · ★★★★★ x1", self.drops.collection("Bob", collection="disney"))
        self.assertEqual(self.drops.ticket_counts("Bob"), {})
        self.assertIn("empty", self.drops.collection("Alice", collection="disney"))

    def test_shield_blocks_one_matching_steal_and_is_consumed(self):
        with sqlite3.connect(self.drops.database_path) as db:
            db.execute("INSERT INTO collections VALUES (?, ?, ?)", ("alice", "Moana", 1))
            db.execute("INSERT INTO ticket_inventory VALUES (?, ?, ?, ?)",
                       ("alice", "defend", "legendary", 1))
            db.execute("INSERT INTO ticket_inventory VALUES (?, ?, ?, ?)",
                       ("bob", "steal", "rare", 1))
        self.assertIn("Protected", self.drops.defend_card("Alice", "1112"))
        self.assertIn("matching ticket", self.drops.steal_card("Bob", "Alice", "1112"))
        self.assertIn("1 protected", self.drops.collection("Alice"))
        with sqlite3.connect(self.drops.database_path) as db:
            db.execute("INSERT INTO ticket_inventory VALUES (?, ?, ?, ?)",
                       ("bob", "steal", "legendary", 2))
        self.assertIn("blocked", self.drops.steal_card("Bob", "Alice", "1112"))
        self.assertIn("B1112 · Moana · ★★★★★ x1", self.drops.collection("Alice"))
        self.assertNotIn("protected", self.drops.collection("Alice"))
        self.assertIn("empty", self.drops.collection("Bob"))
        self.assertEqual(self.drops.ticket_counts("Bob"), {("steal", "legendary"): 1,
                                                         ("steal", "rare"): 1})
        self.assertIn("stole", self.drops.steal_card("Bob", "Alice", "1112"))
        self.assertIn("B1112 · Moana", self.drops.collection("Bob"))



class CardIdentityTests(unittest.TestCase):
    def test_renaming_keeps_inventory_and_spoofing_does_not_share_it(self):
        from bot.card_players import RoomCardPlayers

        directory = self.enterContext(tempfile.TemporaryDirectory())
        drops = CollectibleDrops(Path(directory) / "cards.sqlite")
        players = RoomCardPlayers()
        alice = players.observe("Princess", "alice42")
        drops.spawn(species="disney", tier="legendary")
        drops.catch(alice)
        spoof = players.observe("Princess", "bob42")
        self.assertEqual(len(players.find_display("Princess")), 2)
        self.assertIn("empty", drops.collection(spoof))
        renamed = players.observe("New Princess", "ALICE42")
        self.assertIn("B1112 · Moana", drops.collection(renamed))
        self.assertEqual(players.find_display("Princess"), [spoof])
        self.assertEqual(players.find_display("@new princess"), [renamed])
        self.assertEqual(players.find_display("alice42"), [])
        self.assertIsNone(players.observe("New Princess", ""))

    def test_stale_display_names_expire(self):
        from bot.card_players import RoomCardPlayers

        now = [100.0]
        players = RoomCardPlayers(clock=lambda: now[0])
        players.observe("Princess", "alice42")
        now[0] += 301
        self.assertEqual(players.find_display("Princess"), [])
