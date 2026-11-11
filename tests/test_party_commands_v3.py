"""CrowBot V3 public party commands, including !tod <name>."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from bot.commands import CommandHandler


class PartyCommandTests(unittest.TestCase):
    def setUp(self):
        self.patches = [
            patch("bot.commands.MusicResolver"),
            patch("bot.commands.get_shared_youtube_provider"),
            patch("bot.commands.CollectibleDrops"),
        ]
        for p in self.patches:
            p.start()
        self.handler = CommandHandler(MagicMock(), MagicMock())

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def test_tod_targets_unseen_username_as_truth(self):
        with patch("bot.commands.random.choice", return_value=True):
            response = self.handler.handle("!tod @NewVisitor", "Host")
        self.assertIn("TRUTH", response)
        self.assertIn("👤 NewVisitor", response)

    def test_tod_targets_multiple_word_name_as_dare(self):
        with patch("bot.commands.random.choice", return_value=False):
            response = self.handler.handle("!tod Mary Jane", "Host")
        self.assertIn("DARE", response)
        self.assertIn("👤 Mary Jane", response)

    def test_tod_with_no_name_targets_sender(self):
        response = self.handler.handle("!tod", "Host")
        self.assertIn("👤 Host", response)

    def test_truth_and_dare_allow_direct_names(self):
        self.assertIn("👤 NewVisitor", self.handler.handle("!truth NewVisitor", "Host"))
        self.assertIn("👤 NewVisitor", self.handler.handle("!dare NewVisitor", "Host"))

    def test_new_game_commands(self):
        commands = (
            ("!wyr", "WOULD YOU RATHER"),
            ("!nhie", "NEVER HAVE I EVER"),
            ("!8ball will it rain", "CrowBot says"),
            ("!riddle", "RIDDLE"),
        )
        for command, expected in commands:
            with self.subTest(command=command):
                self.assertIn(expected, self.handler.handle(command, "Alice"))

    def test_riddle_answer_via_ra(self):
        self.handler.party_games.riddle = {"question": "Test?", "answer": "clock"}
        self.assertIn("solved it", self.handler.handle("!ra clock", "Alice"))

    def test_artist_autoplay_and_music_language_commands(self):
        dj = MagicMock()
        dj.label = "OFF · Any language"
        dj.language = ""
        dj.enabled = False
        dj.set_artist.return_value = "ARTIST DJ: Arijit Singh · Hindi"
        dj.set_autoplay.return_value = "YOUTUBE AUTOPLAY · Hindi"
        dj.set_language.return_value = "OFF · Hindi"
        self.handler.dj_controller = dj
        self.assertIn(
            "ARTIST DJ: Arijit Singh",
            self.handler.handle("!dj Arijit Singh", "Alice"),
        )
        dj.set_artist.assert_called_once_with("Arijit Singh")
        self.handler.handle("!language Hindi", "Alice")
        dj.set_language.assert_called_once_with("Hindi")
        self.handler.handle("!autoplay on", "Alice")
        dj.set_autoplay.assert_called_with(True)
        self.handler.handle("!autoplay off", "Alice")
        dj.set_autoplay.assert_called_with(False)
        self.handler.handle("!dj off", "Alice")
        dj.off.assert_called_once()

    def test_manual_petdrop_spawns_and_has_room_cooldown(self):
        self.handler.collectibles.active = None
        self.handler.collectibles.expired.return_value = False
        self.handler.collectibles.spawn.return_value = (
            "✨ WILD CAT DROP! 🐱 Mochi [COMMON] Type !catch!"
        )
        permissions = self.handler.room_permissions = SimpleNamespace(
            owner="Alice", is_owner=lambda account: account == "Alice"
        )
        owner = self.handler.card_players.observe("Fancy Alice", permissions.owner)
        self.assertIn("verified room owner", self.handler.handle("!drop disney", "Alice"))
        first = self.handler.handle("!petdrop disney 3", "Fancy Alice", card_player=owner)
        self.assertIn("WILD CAT", first)
        self.assertIn("Next manual drop", self.handler.handle(
            "!petdrop", "Fancy Alice", card_player=owner
        ))
        self.handler.collectibles.spawn.assert_called_once()

    def test_drops_status_shows_next_automatic_spawn(self):
        self.handler.collectibles.active = None
        self.handler.collectibles.expired.return_value = False
        self.handler.next_auto_drop_at = __import__("time").monotonic() + 120
        self.handler.collectibles.next_auto_drop_kind.return_value = "creature"
        message = self.handler.handle("!drops", "Alice")
        self.assertIn("Next creature drop", message)

    def test_stop_disables_autoplay(self):
        dj = MagicMock()
        dj.enabled = True
        self.handler.dj_controller = dj
        self.handler.handle("!stop", "Alice")
        dj.set_autoplay.assert_called_with(False)
        self.handler.music_controller.stop.assert_called()

    def test_help_pages_keep_commands_on_separate_lines(self):
        pages = {
            "": ("help music", "help games", "help cards", "help fun", "help system"),
            "music": ("p", "ytsearch", "q", "np", "djstatus", "help playback", "help dj"),
            "playback": ("s", "pa", "r", "stop", "rm", "clear"),
            "dj": ("dj", "autoplay", "language"),
            "games": ("help connect4", "help tictactoe", "help trivia", "help arena", "help hangman", "rps", "spin", "top"),
            "connect4": ("c4", "join", "drop", "board", "end4"),
            "tictactoe": ("ttt", "accept", "move", "tttboard", "tttend"),
            "trivia": ("quiz", "a", "riddle", "ra", "guess", "g"),
            "hangman": ("hangman", "hm", "clue"),
            "arena": ("duel",),
            "cards": ("drops", "catch", "collection", "rarities", "help tickets"),
            "tickets": ("steal", "defend", "unprotect", "sacrifice"),
            "fun": ("tod", "truth", "dare", "wyr", "nhie", "8ball", "roast", "j", "meme", "question"),
            "system": ("ping", "whoami", "mods", "requestmod", "locks", "help admin", "help owner"),
            "admin": ("lock", "unlock", "welcome", "welcometest"),
            "owner": ("linkowner", "approvemod", "removemod", "petdrop"),
        }
        for prefix in ("!", "/"):
            self.handler.set_prefix(prefix)
            for page, commands in pages.items():
                with self.subTest(prefix=prefix, page=page):
                    response = self.handler.handle(f"{prefix}help {page}", "Alice")
                    lines = response.splitlines()
                    self.assertEqual(lines[1], "")
                    entries = [line for line in lines if line.startswith(prefix)]
                    for command in commands:
                        self.assertTrue(any(
                            line.startswith(f"{prefix}{command} ") for line in entries
                        ), (command, response))
                    for line in entries:
                        syntax = line.split(" · ", 1)[0]
                        self.assertIn(syntax[1:].split()[0], self.handler.commands)
                        self.assertNotIn(prefix, syntax[1:])
            self.assertEqual(self.handler.handle(f"{prefix}help pets", "Alice"),
                             self.handler.handle(f"{prefix}help cards", "Alice"))

    def test_hangman_clues_work_with_or_without_prefix(self):
        self.handler.set_prefix("/")
        reply = self.handler.handle("/hangman", "Alice")
        self.assertIn("/hm <letter or word>\n/clue", reply)
        self.assertIn("CLUE 1/3\nCategory:", self.handler.handle("clue", "Bob"))
        self.assertIn("CLUE 2/3\n", self.handler.handle("/clue", "Bob"))
        self.assertIn("CLUE 3/3\n", self.handler.handle("Clue", "Bob"))

    def test_hangman_round_is_shared_across_players(self):
        self.handler.hangman._remaining = [("piano", "Music", "A keyboard instrument.")]
        self.assertIn("ROOM HANGMAN", self.handler.handle("!hangman", "Alice"))
        self.assertIn("already running", self.handler.handle("!hangman", "Bob"))
        self.assertIn("Correct", self.handler.handle("!hm p", "Bob"))
        self.assertIn("CLUE 1/3", self.handler.handle("clue", "Charlie"))
        self.assertIn("Round ended", self.handler.handle("!hangman end", "Charlie"))

    def test_steal_uses_exact_display_name_and_rejects_duplicates(self):
        players = self.handler.card_players
        alice = players.observe("Alice", "alice123")
        target = players.observe("Princess Rose", "rose123")
        self.handler.collectibles.steal_card.return_value = "success"
        self.assertIn("must chat", self.handler.handle(
            "!steal @rose123 B1112", "Alice", card_player=alice
        ))
        self.assertEqual("success", self.handler.handle(
            "!steal @Princess Rose B1112", "Alice", card_player=alice
        ))
        self.handler.collectibles.steal_card.assert_called_once_with(alice, target, "B1112")
        players.observe("Princess Rose", "other123")
        self.assertIn("share that display name", self.handler.handle(
            "!steal @Princess Rose B1112", "Alice", card_player=alice
        ))
        self.handler.collectibles.steal_card.assert_called_once()


if __name__ == "__main__":
    unittest.main()
