import random
import re
import unittest

from bot.hangman import Hangman
from bot.hangman_words import WORDS


class HangmanTests(unittest.TestCase):
    def setUp(self):
        self.game = Hangman(random.Random(4))
        self.game._remaining = [("piano", "Music", "A keyboard instrument.")]

    def test_word_bank_has_500_distinct_general_words(self):
        self.assertEqual(len(WORDS), 500)
        self.assertEqual(len({word for word, _, _ in WORDS}), 500)
        for word, category, definition in WORDS:
            self.assertRegex(word, r"^[a-z]{3,20}$")
            self.assertTrue(category and definition)
            self.assertIsNone(re.search(rf"\b{word}\b", definition, re.IGNORECASE))

    def test_clues_appear_individually_with_line_breaks(self):
        self.game.start("Alice")
        self.assertEqual(self.game.clue(), "💡 CLUE 1/3\nCategory: Music")
        self.assertEqual(self.game.clue(), "💡 CLUE 2/3\nA keyboard instrument.")
        self.assertEqual(self.game.clue(), "💡 CLUE 3/3\n5 letters. Starts with P.")
        self.assertIn("All 3", self.game.clue())
        self.assertEqual(self.game.misses, 0)

    def test_guesses_and_repeated_round_start(self):
        self.assertIn("_ _ _ _ _\n", self.game.start("Alice"))
        self.assertIn("already running", self.game.start("Bob"))
        self.assertIn("p _ _ _ _", self.game.guess("Bob", "P"))
        self.assertIn("Misses 1/6", self.game.guess("Bob", "x"))
        self.assertIn("Misses 1/6", self.game.guess("Bob", "X"))
        self.assertIn("guessed the word!\npiano", self.game.guess("Bob", "PIANO"))
        self.assertIsNone(self.game.word_entry)

    def test_six_distinct_misses_reveal_the_answer(self):
        self.game.start("Alice")
        for guess in "bcdefg":
            reply = self.game.guess("Bob", guess)
        self.assertEqual(reply, "Game over! The word was:\npiano")
        self.assertIsNone(self.game.word_entry)

    def test_deck_has_no_repeats_and_room_state_is_independent(self):
        game = Hangman(random.Random(7))
        other_room = Hangman(random.Random(8))
        seen = set()
        for _ in range(500):
            game.start("Alice")
            seen.add(game.word_entry[0])
            game.end("Alice")
        self.assertEqual(len(seen), 500)
        self.assertIsNone(other_room.word_entry)
        self.assertIn("HANGMAN", game.start("Alice"))
