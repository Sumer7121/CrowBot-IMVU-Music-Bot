"""One offline Hangman game per room."""
import random
import unicodedata

from bot.hangman_words import WORDS


def _answer_key(text):
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold())
                   if char.isalnum())


class Hangman:
    MAX_MISSES = 6

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self._remaining = []
        self.word_entry = None
        self.starter = None
        self.guessed = set()
        self.letters = set()
        self.misses = 0
        self.clues_used = 0

    def start(self, username, prefix="!"):
        if self.word_entry is not None:
            return "A Hangman round is already running.\n" + self._board()
        if not self._remaining:
            self._remaining = list(WORDS)
            self.rng.shuffle(self._remaining)
        self.word_entry = self._remaining.pop()
        self.starter = username.casefold()
        self.guessed.clear()
        self.letters.clear()
        self.misses = self.clues_used = 0
        return (
            "🎯 HANGMAN\n\n" + self._board()
            + f"\n\n{prefix}hm <letter or word>\n{prefix}clue · Reveal one of 3 clues"
        )

    def _board(self):
        word = self.word_entry[0]
        masked = " ".join(char if char in self.letters else "_" for char in word)
        tried = ", ".join(sorted(self.letters)) or "none"
        return f"{masked}\nMisses {self.misses}/{self.MAX_MISSES}\nLetters tried: {tried}"

    def guess(self, username, answer, prefix="!"):
        if self.word_entry is None:
            return f"No Hangman round is running. Use {prefix}hangman."
        key = _answer_key(answer)
        if not key:
            return f"Use {prefix}hm <letter or word>."
        if key in self.guessed:
            return "That guess was already tried.\n" + self._board()

        self.guessed.add(key)
        word = self.word_entry[0]
        if key == word:
            self.word_entry = None
            return f"🎉 {username} guessed the word!\n{word}"
        if len(key) == 1:
            self.letters.add(key)
            if set(word) <= self.letters:
                self.word_entry = None
                return f"🎉 {username} completed the word!\n{word}"
            if key in word:
                return "✅ Correct!\n" + self._board()
        self.misses += 1
        if self.misses == self.MAX_MISSES:
            self.word_entry = None
            return f"Game over! The word was:\n{word}"
        return "❌ Try again.\n" + self._board()

    def clue(self, prefix="!"):
        if self.word_entry is None:
            return f"No Hangman round is running. Use {prefix}hangman."
        if self.clues_used == 3:
            return "All 3 clues have been revealed."
        word, category, definition = self.word_entry
        clues = (f"Category: {category}", definition,
                 f"{len(word)} letters. Starts with {word[0].upper()}.")
        clue = clues[self.clues_used]
        self.clues_used += 1
        return f"💡 CLUE {self.clues_used}/3\n{clue}"

    def end(self, username):
        if self.word_entry is None:
            return "No Hangman round is running."
        if username.casefold() != self.starter:
            return "Only the player who started this round can end it."
        word = self.word_entry[0]
        self.word_entry = None
        return f"Round ended. The word was:\n{word}"
