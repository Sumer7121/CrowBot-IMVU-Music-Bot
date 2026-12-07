from urllib.parse import urlparse
import random
import re
import time

from PySide6.QtCore import QObject, QThread, Signal, Slot

from bot.blackjack import Blackjack
from bot.fun_actions import FunActions
from bot.coins import CoinWallet
from database.users import UserManager
from music.resolver import MusicResolver
from music.youtube_owned import get_shared_youtube_provider
from bot.five_in_a_row import FiveInARow
from bot.party_games import PartyGames
from bot.hangman import Hangman
from bot import party_prompts as prompts
from bot.social_reactions import SocialReactions
from bot.local_ai import LocalAIReplyWorker
from bot.card_players import RoomCardPlayers
from bot.collectibles import (
    CARD_DROP_FILTERS, RARITY_WEIGHT, THEMED_COLLECTIONS, TICKET_TYPES,
    CollectibleDrops, rank_stars,
)
from config.settings import load_settings


# =============================================================
# BACKGROUND MUSIC RESOLVER
# =============================================================

class MusicResolveWorker(QThread):

    progress = Signal(str)
    resolved = Signal(str, str, object)
    failed = Signal(str, str, str)

    def __init__(
        self,
        resolver,
        query,
        username,
        parent=None,
        room_id="legacy",
        session_key="legacy",
        search_only=False,
    ):
        super().__init__(parent)

        self.room_id = room_id
        self.session_key = session_key
        self.resolver = resolver
        self.query = str(query or "").strip()
        self.username = str(username or "").strip()
        self.search_only = search_only

    def run(self):

        try:
            print()
            print(
                "BACKGROUND MUSIC: "
                f"Preparing '{self.query}' "
                f"for {self.username}..."
            )

            if self.search_only:
                results = get_shared_youtube_provider().search_candidates(
                    self.query, limit=5, cancel_check=self.isInterruptionRequested
                )
                if not self.isInterruptionRequested():
                    self.resolved.emit(self.username, self.query, {"search_results": results})
                return

            result = self.resolver.resolve(
                self.query, requested_by=self.username,
                room_id=self.room_id, session_key=self.session_key,
                cancel_check=self.isInterruptionRequested,
                progress_callback=self.progress.emit,
            )
            if self.isInterruptionRequested():
                path = (result or {}).get("temporary_file")
                if path:
                    get_shared_youtube_provider().release_room_track(
                        path, self.room_id, self.session_key
                    )
                return

            if not result:
                self.failed.emit(
                    self.username,
                    self.query,
                    (
                        "No playable tracks "
                        f"found for: {self.query}"
                    ),
                )
                return

            self.resolved.emit(
                self.username,
                self.query,
                result,
            )

        except Exception as error:

            self.failed.emit(
                self.username,
                self.query,
                str(error),
            )


# =============================================================
# COMMAND HANDLER
# =============================================================

class CommandHandler(QObject):

    # Emitted after a background !play request finishes.
    #
    # We will connect this to live IMVU output in the next stage.
    async_response = Signal(str, str)

    def __init__(
        self,
        music_controller,
        user_manager=None,
        prefix="!",
    ):
        super().__init__()

        self.music_controller = music_controller

        self.user_manager = (
            user_manager
            if user_manager
            else UserManager()
        )

        self.prefix = prefix or "!"
        self.coin_wallet = CoinWallet()
        self.blackjack_game = Blackjack(wallet=self.coin_wallet)
        self.fun_actions = FunActions()
        self.bot_mood = "chill"
        self._bot_mood_until = 0.0

        # -----------------------------------------------------
        # UNIFIED MUSIC RESOLVER
        # -----------------------------------------------------

        self.music_resolver = MusicResolver(
            timeout=10,
        )
        # Set by RoomSession. Each IMVU room has its own AutoDJ.
        self.dj_controller = None

        # -----------------------------------------------------
        # YOUTUBE SEARCH PROVIDER
        # -----------------------------------------------------

        self.youtube_search = get_shared_youtube_provider()

        # -----------------------------------------------------
        # FIFO MUSIC PREPARATION
        # -----------------------------------------------------
        #
        # Song requests are prepared one at a time.
        #
        # This prevents multiple yt-dlp / FFmpeg preparation
        # jobs from running simultaneously and guarantees that
        # requests enter MusicController in request order.
        #
        # Example:
        #
        #   Request A
        #   Request B
        #   Request C
        #
        # Preparation:
        #
        #   A -> B -> C
        #
        # Playback queue therefore remains:
        #
        #   A -> B -> C
        #
        self.music_prepare_queue = []
        self.active_music_worker = None
        self.room_id = "legacy"
        self.room_session = "legacy"
        self._music_shutting_down = False
        self._active_music_cancelled = False

        # -----------------------------------------------------
        # COMMANDS
        # -----------------------------------------------------

        self.commands = {
            "play": self.play,
            "dj": self.artist_dj,
            "autoplay": self.autoplay,
            "language": self.music_language,
            "lang": self.music_language,
            "djstatus": self.dj_status,
            "ytsearch": self.ytsearch,
            "queue": self.show_queue,
            "nowplaying": self.now_playing,
            "np": self.now_playing,
            "skip": self.skip,
            "pause": self.pause,
            "resume": self.resume,
            "stop": self.stop,
            "clear": self.clear,
            "remove": self.remove,

            # Fun commands
            "joke": self.joke,
            "roast": self.roast,
            "truth": self.truth,
            "dare": self.dare,
            "tod": self.truth_or_dare,
            "truthordare": self.truth_or_dare,

            # Separate chat-only fun-actions menu; names stay free-form text.
            "fun": self.fun_actions.fun_menu,
            "actions": self.fun_actions.fun_menu,
            "funactions": self.fun_actions.fun_menu,
            "slap": self.fun_actions.slap,
            "slapp": self.fun_actions.slap,
            "thro": self.fun_actions.throw,
            "throw": self.fun_actions.throw,
            "kick": self.fun_actions.kick,
            "oven": self.fun_actions.oven,
            "industrialoven": self.fun_actions.oven,
            "industrial-oven": self.fun_actions.oven,
            "smash": self.fun_actions.smash,
            "yeet": self.fun_actions.yeet,
            "bonk": self.fun_actions.bonk,
            "hug": self.fun_actions.hug,
            "highfive": self.fun_actions.highfive,
            "flirt": self.flirt_command,
            "romance": self.romance_command,
            "mood": self.mood_command,

            # Tic-Tac-Toe
            "ttt": self.tic_tac_toe,
            "accept": self.accept_tic_tac_toe,
            "move": self.tic_tac_toe_move,
            "tttboard": self.tic_tac_toe_board,
            "tttend": self.tic_tac_toe_end,

            "c4": self.five_start,
            "join": self.five_accept,
            "drop": self.drop_command,
            "board": self.five_board,
            "end4": self.five_end,
            "five": self.five_start,
            "fiveaccept": self.five_accept,
            "fivemove": self.five_move,
            "fiveboard": self.five_board,
            "fiveend": self.five_end,
            "quiz": self.trivia_start,
            "a": self.trivia_answer,
            "guess": self.guess_start,
            "hangman": self.hangman_command,
            "hm": self.hangman_command,
            "clue": self.hangman_command_clue,
            "g": self.guess_answer,
            "rps": self.rock_paper_scissors,
            "top": self.game_scores,
            "catch": self.catch_collectible,
            "petdrop": self.pet_drop_manual,
            "defend": self.defend_collectible,
            "steal": self.steal_collectible,
            "sacrifice": self.sacrifice_collectible,
            "unprotect": self.unprotect_collectible,
            "lock": self.lock_command,
            "unlock": self.unlock_command,
            "locks": self.list_locked_commands,
            "mods": self.list_mods,
            "whoami": self.whoami,
            "linkowner": self.owner_link_help,
            "requestmod": self.request_mod_help,
            "approvemod": self.approve_mod,
            "removemod": self.remove_mod,
            "welcome": self.configure_welcome,
            "welcometest": self.preview_welcome,
            "drops": self.drop_status,
            "dropstatus": self.drop_status,
            "collection": self.show_collection,
            "cats": self.show_collection,
            "dogs": self.show_collection,
            "pets": self.show_collection,
            "c": self.hidden_card_catalog,  # Owner-only utility; intentionally omitted from help menus.
            "rarities": self.pet_rarities,
            "spin": self.spin_bottle,
            "question": self.question,
            "questions": self.question,
            "wyr": self.would_you_rather,
            "wouldyourather": self.would_you_rather,
            "nhie": self.never_have_i_ever,
            "neverhaveiever": self.never_have_i_ever,
            "8ball": self.magic_eight_ball,
            "riddle": self.riddle_start,
            "ra": self.riddle_answer,
            "duel": self.duel_player,
            "qotd": self.question,
            "h": self.help,
            "p": self.play,
            "q": self.show_queue,
            "s": self.skip,
            "pa": self.pause,
            "r": self.resume,
            "rm": self.remove,
            "j": self.joke,
            "joke18": self.adult_joke,
            "meme": self.meme,
            "memes": self.meme,
            "tr": self.truth,
            "d": self.dare,
            "tt": self.tic_tac_toe,
            "m": self.tic_tac_toe_move,
            "blackjack": self.blackjack,
            "bj": self.blackjack,
            "hit": self.blackjack_hit,
            "stand": self.blackjack_stand,
            "double": self.blackjack_double,
            "bjhand": self.blackjack_hand,
            "bjquit": self.blackjack_quit,
            "bjstats": self.blackjack_stats,
            "bjtop": self.blackjack_top,
            "coins": self.coins,
            "balance": self.coins,
            "richlist": self.richlist,
            "baltop": self.richlist,

            "help": self.help,
            "ping": self.ping,
        }

        # -----------------------------------------------------
        # SOCIAL / GAME STATE
        # -----------------------------------------------------

        # Public commands intentionally have no role gate.
        self.permissions = {}

        self.jokes = [
            "Why did the computer go to therapy? It had too many unresolved issues.",
            "Why was the keyboard exhausted? It had two shifts.",
            "Why did the developer go broke? They used up all their cache.",
            "Why do programmers prefer dark mode? Because light attracts bugs.",
            "I told my computer I needed a break. It said: No problem, I'll go to sleep.",
            "Why was the music bot calm? It knew how to handle the queue.",
            "What do you call eight hobbits? A hobbyte.",
            "Why did the scarecrow get promoted? He was outstanding in his field.",
            "I tried to organize a hide-and-seek tournament, but good players are hard to find.",
            "Why don't skeletons fight each other? They don't have the guts.",
            "What did one wall say to the other wall? I'll meet you at the corner.",
            "Why did the math book look stressed? It had too many problems.",
            "What do you call fake spaghetti? An impasta.",
            "Why couldn't the bicycle stand up? It was two-tired.",
            "What does a cloud wear under its raincoat? Thunderwear.",
        ]

        self.roasts = [
            "{name}, you bring loading-screen energy to every conversation.",
            "{name}, even autocorrect looked at that and said 'you're on your own.'",
            "{name}, your Wi-Fi has better social skills.",
            "{name}, you're proof that buffering can happen in real life.",
            "{name}, your comeback is still downloading.",
            "{name}, I've seen stronger signals from airplane mode.",
            "{name}, you have the confidence of someone who didn't read the instructions.",
            "{name}, even the queue knows when to move on.",
            "{name}, you're running on 1 percent battery energy today.",
            "{name}, that was bold for someone whose brain just hit snooze.",
            "{name}, your plot twist needs a software update.",
            "{name}, you make lag look productive.",
        ]

        self.truths = [
            "What is the most embarrassing song you secretly like?",
            "What is the funniest mistake you've made recently?",
            "What is something you've pretended to understand but actually didn't?",
            "Who was your first crush?",
            "What is the weirdest food combination you actually enjoy?",
            "What is your most useless talent?",
            "What is the last thing you searched for?",
            "What is one habit you wish you could instantly change?",
            "What is the longest you've gone without sleeping?",
            "What is something silly you're surprisingly competitive about?",
            "What is the strangest dream you remember?",
            "What is one thing on your bucket list?",
            "What is the funniest excuse you've ever used?",
            "What is a movie everyone loves that you don't?",
            "What is something you've never told your friends because it seemed too random?",
        ]

        self.dares = [
            "Type your next message using only capital letters.",
            "Use a dramatic movie-trailer voice for your next sentence.",
            "Give someone in the room a genuine compliment.",
            "Describe your day using only three words.",
            "Change your status to something funny for five minutes.",
            "Type a sentence without using the letter E.",
            "Tell the room your best terrible joke.",
            "Write a two-line poem about the person who dared you.",
            "Speak in questions for your next three messages.",
            "Describe yourself as if you were a video-game character.",
            "Make up a ridiculous superhero name for yourself.",
            "Use three random emojis to describe your mood.",
            "Give your favorite song a completely different title.",
            "Say something nice about the last person who spoke.",
            "Invent a fake fact about CrowBot that is obviously ridiculous.",
        ]

        # One pending challenge and one active game are enough for
        # a single IMVU room/session.
        self.ttt_pending = None
        self.ttt_game = None
        self.five_game = FiveInARow()
        self.party_games = PartyGames()
        self.hangman = Hangman()
        self.social = SocialReactions()
        self.collectibles = CollectibleDrops()
        self.card_players = RoomCardPlayers()
        self.card_player = None
        ai_settings = load_settings()
        self.local_ai_enabled = bool(ai_settings.get("local_ai_enabled", False))
        self.ai_commentary_enabled = bool(ai_settings.get("ai_commentary_enabled", False))
        self.local_ai_endpoint = ai_settings.get(
            "local_ai_endpoint", "http://127.0.0.1:11434"
        )
        self.local_ai_model = ai_settings.get("local_ai_model", "auto")
        self._local_ai_workers = set()
        self._ai_recent_replies = []
        self._next_ai_commentary_at = 0.0
        self.last_pet_drop_at = None
        self.next_auto_drop_at = None
        self.adult_jokes = False

        # -----------------------------------------------------
        # OBSERVED IMVU USERS
        # -----------------------------------------------------

        # CrowBot learns real IMVU usernames as users send
        # messages/commands during the current bot session.
        #
        # key   = lowercase username
        # value = original IMVU username/capitalization
        self.known_users = {}
        self.last_seen_users = {}
        self.spin_user_ttl_seconds = 300

# =========================================================
    # PREFIX
    # =========================================================

    def set_prefix(self, prefix):

        prefix = str(prefix or "").strip()

        if not prefix:
            prefix = "!"

        self.prefix = prefix

    # =========================================================
    # COMMAND HANDLER
    # =========================================================

    def handle(
        self,
        message,
        username="Owner",
        *,
        card_player=None,
    ):

        if not message:
            return "Empty command."

        message = message.strip()

        if not message.startswith(
            self.prefix
        ):
            return self.handle_room_chat(username, message)

        command_text = (
            message[len(self.prefix):]
            .strip()
        )

        if not command_text:
            return "Enter a command."

        parts = command_text.split()

        command = parts[0].lower()
        arguments = parts[1:]

        if command not in self.commands:

            return (
                f"Unknown command: "
                f"{self.prefix}{command}"
            )

        # Remember the real IMVU username automatically.
        self._remember_user(username)

        # All CrowBot commands are public room commands.
        # No DJ / Moderator / Owner role check is performed here.
        previous_player = self.card_player
        self.card_player = card_player
        try:
            return self.commands[command](arguments, username)
        finally:
            self.card_player = previous_player

    def handle_room_chat(self, username, message):
        """Reply to direct CrowBot mentions and optionally react to room chat."""
        username = self._remember_user(username)
        message = str(message or "").strip()
        if message.casefold() == "clue" and self.hangman.word_entry is not None:
            return self.hangman.clue(self.prefix)
        fallback = self.social.mention(username, message, self.prefix)
        if fallback:
            self._update_personality_from_message(message)
            mood = self._current_personality_mood()
            if self.local_ai_enabled:
                self._queue_local_ai_reply(username, message, "mention", fallback)
                return None
            if mood == "mad":
                return self.social.pick("mood_mad", (
                    "😤 That was rude. I'm choosing peace, but I'm keeping score.",
                    "🧊 CrowBot is mildly offended. Try again with a little respect.",
                    "😒 I can take a joke; that one needs a software update.",
                ))
            if mood == "flirty":
                return self.social.pick("mood_flirty", (
                    f"😏 Careful, {username}; keep that up and I'll save you the best seat.",
                    f"🌹 {username}, I was going to play it cool. You made that difficult.",
                    f"💌 {username}, you're making my tough-bot act crack.",
                ))
            return fallback

        now = time.monotonic()
        if (self.local_ai_enabled and self.ai_commentary_enabled
                and now >= self._next_ai_commentary_at):
            self._next_ai_commentary_at = now + 90
            self._queue_local_ai_reply(username, message, "commentary")
        return None

    def _set_personality_mood(self, mood, seconds=60):
        self.bot_mood = str(mood or "chill")
        self._bot_mood_until = time.monotonic() + max(0, seconds)

    def _current_personality_mood(self):
        if time.monotonic() >= self._bot_mood_until:
            self.bot_mood = "chill"
        return self.bot_mood

    def _update_personality_from_message(self, message):
        # Called only after an explicit CrowBot mention was recognized.
        direct_text = self.social.addressed_text(message)
        if direct_text is None:
            return
        text = direct_text.casefold()
        if re.search(r"\b(you suck|you're stupid|you are stupid|shut up|idiot|useless|hate you|annoying)\b", text):
            self._set_personality_mood("mad", 55)
        elif re.search(r"\b(flirt|date me|cute|handsome|beautiful|love you|romance|sweetheart|crush)\b", text):
            self._set_personality_mood("flirty", 90)
        elif re.search(r"\b(sad|rough|bad day|tired|stressed|lonely|upset)\b", text):
            self._set_personality_mood("supportive", 60)
        elif re.search(r"\b(thanks|thank you|you're the best|you are the best|haha|lol)\b", text):
            self._set_personality_mood("happy", 45)

    def mood_command(self, arguments, username):
        labels = {
            "chill": "😎 chill and ready with a comeback",
            "mad": "😤 playfully annoyed, but cooling off",
            "flirty": "😏 confident with a soft spot",
            "supportive": "🫶 protective and listening",
            "happy": "✨ in a great mood",
        }
        mood = self._current_personality_mood()
        return f"CrowBot mood: {labels.get(mood, labels['chill'])}."

    def flirt_command(self, arguments, username):
        self._set_personality_mood("flirty", 90)
        return self.fun_actions.flirt(arguments, username)

    def romance_command(self, arguments, username):
        self._set_personality_mood("flirty", 120)
        return self.fun_actions.romance(arguments, username)

    def _queue_local_ai_reply(self, username, message, mode, fallback=""):
        worker = LocalAIReplyWorker(
            username, message, self.local_ai_endpoint, self.local_ai_model,
            mode, fallback, tuple(self._ai_recent_replies),
            self._current_personality_mood(),
        )
        worker.completed.connect(self._local_ai_reply_completed)
        worker.finished.connect(lambda current=worker: self._release_local_ai_worker(current))
        self._local_ai_workers.add(worker)
        worker.start()

    def _local_ai_reply_completed(self, username, reply, fallback):
        recent = {previous.casefold() for previous in self._ai_recent_replies}
        reply = " ".join(str(reply or "").split()).strip()
        if not reply or reply.casefold() in recent:
            reply = str(fallback or "").strip()
        if reply and reply.casefold() in recent:
            reply = self.social.mention_reply(username)
        if reply:
            self._ai_recent_replies.append(reply)
            self._ai_recent_replies = self._ai_recent_replies[-8:]
            self.async_response.emit(username, reply)

    def _release_local_ai_worker(self, worker):
        self._local_ai_workers.discard(worker)
        worker.deleteLater()

    # =========================================================
    # URL VALIDATION
    # =========================================================

    def is_valid_url(
        self,
        url,
    ):

        try:

            parsed = urlparse(url)

            return (
                parsed.scheme
                in (
                    "http",
                    "https",
                )
                and bool(
                    parsed.netloc
                )
            )

        except Exception:
            return False

    # =========================================================
    # PLAY
    # =========================================================

    def play(
        self,
        arguments,
        username,
    ):

        if arguments == ["m"]:
            return self.help(["music"], username)

        if not arguments:

            current = (
                self.music_controller
                .get_current_song()
            )

            if current:

                title = current.get(
                    "title",
                    "Unknown",
                )

                return (
                    f"Currently playing: "
                    f"{title}"
                )

            return "Queue is empty."

        first_argument = arguments[0]

        # -----------------------------------------------------
        # DIRECT URL
        #
        # Direct URLs do not require searching/downloading,
        # so they remain immediate.
        # -----------------------------------------------------

        try:
            host = (urlparse(first_argument).hostname or "").casefold()
        except ValueError:
            host = ""
        youtube_link = any(
            host == domain or host.endswith("." + domain)
            for domain in ("youtube.com", "youtu.be", "youtube-nocookie.com")
        )
        if self.is_valid_url(first_argument) and not youtube_link:

            url = first_argument

            title = " ".join(
                arguments[1:]
            ).strip()

            if not title:
                title = url

            track = {
                "title": title,
                "url": url,
                "requested_by": username,
                "source": "direct",
            }

            added = (
                self.music_controller
                .add_song(
                    track
                )
            )

            if not added:

                return (
                    "Could not add the track "
                    "to the music queue."
                )

            current = (
                self.music_controller
                .get_current_song()
            )

            if current == track:

                return (
                    f"Now playing: "
                    f"{title}"
                )

            return (
                f"Added to queue: "
                f"{title}"
            )

        # -----------------------------------------------------
        # SEARCH QUERY
        #
        # yt-dlp resolution happens in a QThread.
        # -----------------------------------------------------

        query = " ".join(
            arguments
        ).strip()

        if not query:

            return (
                f"Usage: {self.prefix}play "
                "<song, artist, or URL>"
            )

        self.start_music_resolve(
            query,
            username,
        )

        # Return immediately.
        #
        # This means IMVU chat does not have to wait for
        # yt-dlp search/download/FFmpeg preparation.
        return (
            f"Preparing: {query}"
        )

    # =========================================================
    # START BACKGROUND MUSIC RESOLUTION
    # =========================================================

    def start_music_resolve(
        self,
        query,
        username,
        search_only=False,
    ):
        """
        Add a music request to the FIFO preparation queue.

        Only one MusicResolveWorker is allowed to run at a time.
        """

        if self._music_shutting_down:
            return
        request = {
            "query": str(query or "").strip(),
            "username": str(username or "").strip(),
            "search_only": search_only,
        }

        self.music_prepare_queue.append(
            request
        )

        position = len(
            self.music_prepare_queue
        )

        if self.active_music_worker is not None:
            position += 1

        print()
        print(
            "BACKGROUND MUSIC FIFO: "
            f"Queued {username}: {query}"
        )

        print(
            "BACKGROUND MUSIC FIFO: "
            f"Preparation position: {position}"
        )

        self.start_next_music_resolve()

    # =========================================================
    # START NEXT FIFO REQUEST
    # =========================================================

    def start_next_music_resolve(
        self,
    ):
        """
        Start the next queued preparation request.

        If a worker is already running, this method does nothing.
        """

        if self._music_shutting_down or self.active_music_worker is not None:
            return

        if not self.music_prepare_queue:

            print()
            print(
                "BACKGROUND MUSIC FIFO: "
                "Preparation queue is empty."
            )

            return

        request = (
            self.music_prepare_queue.pop(0)
        )

        query = request.get(
            "query",
            "",
        )

        username = request.get(
            "username",
            "",
        )

        worker = MusicResolveWorker(
            self.music_resolver,
            query,
            username,
            self,
            room_id=self.room_id,
            session_key=self.room_session,
            search_only=request.get("search_only", False),
        )

        self.active_music_worker = worker
        self._active_music_cancelled = False

        worker.progress.connect(self.music_preparation_progress)
        worker.resolved.connect(
            self.music_resolve_succeeded
        )

        worker.failed.connect(
            self.music_resolve_failed
        )

        worker.finished.connect(
            self.music_resolve_finished
        )

        print()
        print(
            "BACKGROUND MUSIC FIFO: "
            f"Starting {username}: {query}"
        )

        print(
            "BACKGROUND MUSIC FIFO: "
            f"{len(self.music_prepare_queue)} "
            "request(s) waiting after this one."
        )

        worker.start()

    @Slot(str)
    def music_preparation_progress(self, message):
        if not self._music_shutting_down and not self._active_music_cancelled:
            self.music_controller.status_changed.emit(
                "MUSIC PREPARATION: " + str(message)
            )

    # =========================================================
    # BACKGROUND MUSIC SUCCESS
    # =========================================================

    @Slot(str, str, object)
    def music_resolve_succeeded(
        self,
        username,
        query,
        result,
    ):
        if self._music_shutting_down or self._active_music_cancelled:
            path = (result or {}).get("temporary_file")
            if path:
                self.youtube_search.release_room_track(
                    path, self.room_id, self.room_session
                )
            return

        try:
            if "search_results" in result:
                results = result["search_results"]
                lines = [f"YouTube results for {query}:"]
                for number, item in enumerate(results[:3], 1):
                    lines.append(
                        f"{number}. {item.get('title', 'Unknown')} - "
                        f"{item.get('channel', 'Unknown')} [{item.get('id', '')}]"
                    )
                response = ("\n".join(lines) if results else
                            f"No YouTube results found for: {query}")
                self.async_response.emit(username, response)
                return

            track = dict(
                result
            )

            track[
                "requested_by"
            ] = username

            title = track.get(
                "title",
                "Unknown",
            )

            # This slot runs back on the CommandHandler / Qt
            # thread, so MusicController remains on the main
            # application side.
            added = (
                self.music_controller
                .add_song(
                    track
                )
            )

            if not added:

                response = (
                    "Could not add the track "
                    "to the music queue."
                )

                self.async_response.emit(
                    username,
                    response,
                )

                return

            current = (
                self.music_controller
                .get_current_song()
            )

            if current == track:

                response = (
                    f"Now playing: "
                    f"{title}"
                )

            else:

                response = (
                    f"Added to queue: "
                    f"{title}"
                )

            print()
            print(
                "BACKGROUND MUSIC FIFO: "
                f"{response}"
            )

            self.async_response.emit(
                username,
                response,
            )

        except Exception as error:

            response = (
                "Music preparation failed: "
                f"{error}"
            )

            print()
            print(
                "BACKGROUND MUSIC FIFO ERROR: "
                f"{error}"
            )

            self.async_response.emit(
                username,
                response,
            )

    # =========================================================
    # BACKGROUND MUSIC FAILURE
    # =========================================================

    @Slot(str, str, str)
    def music_resolve_failed(
        self,
        username,
        query,
        error,
    ):
        if self._music_shutting_down or self._active_music_cancelled:
            return

        error = str(
            error or ""
        ).strip()

        if error.startswith(
            "No playable tracks found"
        ):

            response = error

        else:

            response = (
                "Music search failed: "
                f"{error}"
            )

        print()
        print(
            "BACKGROUND MUSIC FIFO ERROR: "
            f"{query}: {error}"
        )

        self.async_response.emit(
            username,
            response,
        )

    # =========================================================
    # FIFO WORKER FINISHED
    # =========================================================

    @Slot()
    def music_resolve_finished(
        self,
    ):
        """
        Clean up the completed worker and automatically start
        the next request in FIFO order.
        """

        worker = self.active_music_worker

        self.active_music_worker = None

        if worker is not None:
            worker.deleteLater()

        print()
        print(
            "BACKGROUND MUSIC FIFO: "
            "Worker finished."
        )

        if self.music_prepare_queue:

            print(
                "BACKGROUND MUSIC FIFO: "
                f"Starting next request. "
                f"{len(self.music_prepare_queue)} "
                "request(s) waiting."
            )

        self.start_next_music_resolve()
    # =========================================================
    # PER-ROOM AUTOMATIC DJ
    # =========================================================

    def _room_dj(self):
        return self.dj_controller

    def artist_dj(self, arguments, username):
        dj = self._room_dj()
        if dj is None:
            return "DJ mode is available inside a connected multi-room session."
        name = " ".join(arguments).strip()
        if not name or name.casefold() in ("status", "help"):
            return (
                "🎧 ARTIST DJ | " + dj.label +
                f"\nUse {self.prefix}dj <artist name> to play the artist continuously, "
                f"or {self.prefix}dj off."
            )
        if name.casefold() in ("off", "stop", "disable"):
            dj.off()
            return "🎧 Artist DJ and autoplay disabled. The current song continues."
        try:
            label = dj.set_artist(name)
            return "🎧 Artist DJ enabled: " + label + (
                " | Waiting for this room's radio to connect."
                if not dj.radio_ready else " | Searching for the first song."
            )
        except ValueError as error:
            return str(error)

    def autoplay(self, arguments, username):
        dj = self._room_dj()
        if dj is None:
            return "Autoplay is available inside a connected multi-room session."
        choice = " ".join(arguments).strip().casefold()
        if not choice or choice == "status":
            return "🎶 AutoDJ | " + dj.label
        if choice in ("on", "yes", "enable", "start"):
            return "🎶 " + dj.set_autoplay(True)
        if choice in ("off", "no", "disable", "stop"):
            return "🎶 " + dj.set_autoplay(False)
        return f"Usage: {self.prefix}autoplay on|off|status"

    def music_language(self, arguments, username):
        dj = self._room_dj()
        if dj is None:
            return "Music language settings are available inside a connected room."
        name = " ".join(arguments).strip()
        if not name:
            return (
                "🌐 DJ language: " + (
                    "Match Current Song" if dj.match_current_language
                    else dj.language.title() if dj.language else "Any"
                ) +
                f"\nUse {self.prefix}language Hindi, Telugu, Tamil, English, match, or off."
            )
        try:
            dj.set_language(name)
        except ValueError as error:
            return "🌐 " + str(error)
        return "🌐 Music discovery language set to " + (
            "Match Current Song" if dj.match_current_language
            else dj.language.title() if dj.language else "Any"
        ) + ". The change affects upcoming AutoDJ songs."

    def dj_status(self, arguments, username):
        dj = self._room_dj()
        if dj is None:
            return "DJ unavailable in this room."
        if not dj.radio_ready:
            status = "Radio not ready — connect this room first."
        elif dj._worker is not None:
            status = "Preparing a track."
        elif dj.enabled:
            status = "Waiting for next track or retry."
        else:
            status = "Off."
        activity = str(dj.last_activity or "")
        error = str(dj.last_error or "")
        response = "🎧 DJ status: " + dj.label + "\n" + status
        if activity:
            response += "\nLast step: " + activity[:200]
        if error:
            response += "\nLast error: " + error[:220]
        return response

    def stop_music_requests(self):
        """Cancel this room's unstarted and in-progress manual downloads."""
        self._music_shutting_down = True
        return self.cancel_music_requests()

    def cancel_music_requests(self):
        """Cancel pending songs while allowing new requests after stop/clear."""
        self._active_music_cancelled = True
        self.music_prepare_queue.clear()
        worker = self.active_music_worker
        if worker is not None:
            worker.requestInterruption()
        return worker

    # =========================================================
    # YOUTUBE SEARCH
    # =========================================================

    def ytsearch(self, arguments, username):
        query = " ".join(arguments).strip()
        if not query:
            return f"Usage: {self.prefix}ytsearch <song or artist>"
        self.start_music_resolve(query, username, search_only=True)
        return f"Searching YouTube: {query}"

    # =========================================================
    # QUEUE
    # =========================================================

    def show_queue(
        self,
        arguments,
        username,
    ):

        queue = (
            self.music_controller
            .get_queue()
        )

        if not queue:
            return "Queue is empty."

        lines = []

        for number, track in enumerate(
            queue,
            start=1,
        ):

            title = track.get(
                "title",
                "Unknown",
            )

            requester = track.get(
                "requested_by",
                "Unknown",
            )

            lines.append(
                f"{number}. {title} "
                f"(requested by "
                f"{requester})"
            )

        return "\n".join(
            lines
        )

    # =========================================================
    # NOW PLAYING
    # =========================================================

    def now_playing(
        self,
        arguments,
        username,
    ):

        song = (
            self.music_controller
            .get_current_song()
        )

        if song:

            title = song.get(
                "title",
                "Unknown",
            )

            requester = song.get(
                "requested_by",
                "Unknown",
            )

            if (
                self.music_controller
                .queue
                .is_paused
            ):

                return (
                    f"Paused: {title} "
                    f"(requested by "
                    f"{requester})"
                )

            return (
                f"Now playing: {title} "
                f"(requested by "
                f"{requester})"
            )

        return (
            "Nothing is playing."
        )

    # =========================================================
    # SKIP
    # =========================================================

    def skip(
        self,
        arguments,
        username,
    ):

        if (
            self.music_controller
            .skip()
        ):

            song = (
                self.music_controller
                .get_current_song()
            )

            if song:

                title = song.get(
                    "title",
                    "Unknown",
                )

                return (
                    "Skipped. "
                    f"Now playing: {title}"
                )

        return "Queue is empty."

    # =========================================================
    # PAUSE
    # =========================================================

    def pause(
        self,
        arguments,
        username,
    ):

        if (
            self.music_controller
            .pause()
        ):

            return "Music paused."

        return (
            "Nothing is currently "
            "playing."
        )

    # =========================================================
    # RESUME
    # =========================================================

    def resume(
        self,
        arguments,
        username,
    ):

        if (
            self.music_controller
            .resume()
        ):

            return "Music resumed."

        return (
            "Nothing is currently "
            "playing."
        )

    # =========================================================
    # STOP
    # =========================================================

    def stop(
        self,
        arguments,
        username,
    ):

        dj = self._room_dj()
        if dj is not None and dj.enabled:
            dj.set_autoplay(False)
        self.cancel_music_requests()
        self.music_controller.stop()

        return "Music stopped. Autoplay is off."

    # =========================================================
    # CLEAR
    # =========================================================

    def clear(
        self,
        arguments,
        username,
    ):

        self.cancel_music_requests()
        self.music_controller.clear_queue()

        return "Queue cleared."

    # =========================================================
    # REMOVE
    # =========================================================

    def remove(
        self,
        arguments,
        username,
    ):

        if not arguments:

            return (
                "Usage: "
                f"{self.prefix}remove "
                "<number>"
            )

        try:

            number = int(
                arguments[0]
            )

        except ValueError:

            return (
                "Queue number must "
                "be a number."
            )

        index = number - 1

        song = (
            self.music_controller
            .remove_song(
                index
            )
        )

        if song:

            title = song.get(
                "title",
                "Unknown",
            )

            return (
                f"Removed: {title}"
            )

        return (
            "Invalid queue number."
        )


    # =========================================================
    # USERNAME MEMORY / RESOLUTION
    # =========================================================

    def _remember_user(
        self,
        username,
    ):
        """
        Remember an observed IMVU username.

        IMVU supplies the actual sender name to CommandHandler.handle().
        We preserve the original capitalization while matching names
        case-insensitively.
        """

        value = str(
            username or ""
        ).strip().lstrip("@")

        if not value:
            return ""

        self.known_users[value.lower()] = value
        self.last_seen_users[value.lower()] = time.monotonic()
        return value

    def _known_user_values(
        self,
    ):
        return sorted(
            self.known_users.values(),
            key=str.lower,
        )

    def _resolve_user(
        self,
        value,
        sender=None,
    ):
        """
        Resolve a remembered room username.

        Matching order:
            1. Sender when no target was supplied
            2. Exact case-insensitive match
            3. Unique starts-with match
            4. Unique contains match

        Returns:
            ("ok", username)
            ("multiple", [usernames])
            ("unknown", query)
        """

        query = str(
            value or ""
        ).strip().lstrip("@")

        if not query:

            sender_name = (
                self._remember_user(
                    sender
                )
            )

            if sender_name:
                return (
                    "ok",
                    sender_name,
                )

            return (
                "unknown",
                "",
            )

        query_lower = (
            query.lower()
        )

        # -----------------------------------------------------
        # EXACT MATCH
        # -----------------------------------------------------

        exact = self.known_users.get(
            query_lower
        )

        if exact:

            return (
                "ok",
                exact,
            )

        users = (
            self._known_user_values()
        )

        # -----------------------------------------------------
        # UNIQUE STARTS-WITH MATCH
        # -----------------------------------------------------

        starts = [
            user
            for user in users
            if user.lower().startswith(
                query_lower
            )
        ]

        if len(starts) == 1:

            return (
                "ok",
                starts[0],
            )

        if len(starts) > 1:

            return (
                "multiple",
                starts,
            )

        # -----------------------------------------------------
        # UNIQUE CONTAINS MATCH
        # -----------------------------------------------------

        contains = [
            user
            for user in users
            if query_lower in user.lower()
        ]

        if len(contains) == 1:

            return (
                "ok",
                contains[0],
            )

        if len(contains) > 1:

            return (
                "multiple",
                contains,
            )

        return (
            "unknown",
            query,
        )

    def _resolve_target(
        self,
        arguments,
        username,
        allow_unknown=False,
    ):

        query = " ".join(
            arguments
        ).strip()

        status, result = (
            self._resolve_user(
                query,
                username,
            )
        )

        if status == "ok":

            return (
                result,
                None,
            )

        if status == "multiple":

            matches = ", ".join(
                result[:6]
            )

            return (
                None,
                (
                    "⚠️ Multiple users match "
                    f'"{query}": {matches}. '
                    "Type a little more of the username."
                ),
            )

        if (
            allow_unknown
            and query
        ):

            return (
                query.lstrip("@"),
                None,
            )

        if query:

            return (
                None,
                (
                    "⚠️ I haven't seen a room user "
                    f'matching "{query}" yet.'
                ),
            )

        sender_name = (
            self._remember_user(
                username
            )
        )

        if sender_name:

            return (
                sender_name,
                None,
            )

        return (
            None,
            "⚠️ I couldn't determine the username.",
        )

    # =========================================================
    # JOKE
    # =========================================================

    def joke(self, arguments, username):
        self._remember_user(username)
        return "😂 JOKE\n" + self.social.pick("jokes_sfw", prompts.JOKES_SFW)

    def adult_joke(self, arguments, username):
        self._remember_user(username)
        return "🌶️ LATE-NIGHT JOKE (mild)\n" + self.social.pick("jokes_adult", prompts.JOKES_ADULT)

    # =========================================================
    # ROAST
    # =========================================================

    def roast(
        self,
        arguments,
        username,
    ):

        self._remember_user(
            username
        )

        target, error = (
            self._resolve_target(
                arguments,
                username,
                allow_unknown=True,
            )
        )

        if error:
            return error

        roast_text = self.social.pick("roasts", prompts.ROASTS).format(
            name=target
        )

        return (
            "🔥 ROAST\n"
            f"{roast_text}"
        )

    # =========================================================
    # TRUTH
    # =========================================================

    def truth(
        self,
        arguments,
        username,
    ):

        self._remember_user(
            username
        )

        target, error = (
            self._resolve_target(
                arguments,
                username,
                allow_unknown=True,
            )
        )

        if error:
            return error

        prompt = self.social.pick("truths", prompts.TOD_TRUTHS)

        return (
            "🎯 TRUTH\n"
            f"👤 {target}\n\n"
            f"{prompt}"
        )

    # =========================================================
    # DARE
    # =========================================================

    def dare(
        self,
        arguments,
        username,
    ):

        self._remember_user(
            username
        )

        target, error = (
            self._resolve_target(
                arguments,
                username,
                allow_unknown=True,
            )
        )

        if error:
            return error

        prompt = self.social.pick("dares", prompts.TOD_DARES)

        return (
            "🔥 DARE\n"
            f"👤 {target}\n\n"
            f"{prompt}"
        )

    # =========================================================
    # TRUTH OR DARE
    # =========================================================

    def truth_or_dare(
        self,
        arguments,
        username,
    ):
        """Random truth/dare for a named player, or the sender when omitted.

        A name can be typed directly (including spaces) even when that person
        has not chatted yet. This is a nomination, not an occupancy check.
        """
        self._remember_user(username)
        target, error = self._resolve_target(
            arguments, username, allow_unknown=True
        )
        if error:
            return error
        if random.choice((True, False)):
            prompt = self.social.pick("truths", prompts.TOD_TRUTHS)
            return f"🎯 TRUTH\n👤 {target}\n\n{prompt}"
        prompt = self.social.pick("dares", prompts.TOD_DARES)
        return f"🔥 DARE\n👤 {target}\n\n{prompt}"

    # =========================================================
    # TIC-TAC-TOE HELPERS
    # =========================================================

    def _normalize_player(
        self,
        value,
    ):

        return str(
            value or ""
        ).strip().lstrip("@").lower()

    def _ttt_number_tile(
        self,
        number,
    ):

        tiles = {
            1: "1️⃣",
            2: "2️⃣",
            3: "3️⃣",
            4: "4️⃣",
            5: "5️⃣",
            6: "6️⃣",
            7: "7️⃣",
            8: "8️⃣",
            9: "9️⃣",
        }

        return tiles.get(
            number,
            str(number),
        )

    def _ttt_render_board(
        self,
        board=None,
    ):

        if board is None:

            if not self.ttt_game:

                return (
                    "No Tic-Tac-Toe game is active."
                )

            board = self.ttt_game[
                "board"
            ]

        cells = []

        for index, value in enumerate(
            board
        ):

            if value == "X":

                cells.append(
                    "❌"
                )

            elif value == "O":

                cells.append(
                    "⭕"
                )

            else:

                cells.append(
                    self._ttt_number_tile(
                        index + 1
                    )
                )

        return (
            f"{cells[0]} │ {cells[1]} │ {cells[2]}\n"
            "──┼──┼──\n"
            f"{cells[3]} │ {cells[4]} │ {cells[5]}\n"
            "──┼──┼──\n"
            f"{cells[6]} │ {cells[7]} │ {cells[8]}"
        )

    def _ttt_winner(
        self,
        board,
    ):

        winning_lines = (
            (0, 1, 2),
            (3, 4, 5),
            (6, 7, 8),
            (0, 3, 6),
            (1, 4, 7),
            (2, 5, 8),
            (0, 4, 8),
            (2, 4, 6),
        )

        for a, b, c in winning_lines:

            if (
                board[a]
                and board[a] == board[b]
                and board[a] == board[c]
            ):

                return board[a]

        return None

    # =========================================================
    # TIC-TAC-TOE CHALLENGE
    # =========================================================

    def tic_tac_toe(
        self,
        arguments,
        username,
    ):
        # Person typing !ttt automatically becomes Player 1.

        player_one = self._remember_user(
            username
        )

        if self.ttt_game:
            return (
                "🎮 A Tic-Tac-Toe game is already active.\n\n"
                f"{self._ttt_render_board()}"
            )

        if self.ttt_pending:
            starter = self.ttt_pending[
                "challenger"
            ]

            if (
                self._normalize_player(starter)
                ==
                self._normalize_player(player_one)
            ):
                return (
                    "🎮 Your challenge is already waiting.\n\n"
                    "👉 Another person should type "
                    f"{self.prefix}accept"
                )

            return (
                "🎮 TIC-TAC-TOE CHALLENGE\n\n"
                f"❌ Player 1: {starter}\n"
                "⭕ Player 2: waiting...\n\n"
                f"👉 Type {self.prefix}accept to play!"
            )

        self.ttt_pending = {
            "challenger": player_one,
        }

        return (
            "🎮 TIC-TAC-TOE CHALLENGE\n\n"
            f"❌ Player 1: {player_one}\n"
            "⭕ Player 2: waiting...\n\n"
            "👉 Next person to type "
            f"{self.prefix}accept joins the game!"
        )

    def accept_tic_tac_toe(
        self,
        arguments,
        username,
    ):
        # Person typing !accept automatically becomes Player 2.

        player_two = self._remember_user(
            username
        )

        if self.ttt_game:
            return (
                "🎮 A Tic-Tac-Toe game is already active."
            )

        if not self.ttt_pending:
            return (
                "🎮 Nobody is waiting for an opponent.\n"
                f"Type {self.prefix}ttt to start a game."
            )

        player_one = self.ttt_pending[
            "challenger"
        ]

        if (
            self._normalize_player(player_one)
            ==
            self._normalize_player(player_two)
        ):
            return (
                "😄 You started this game.\n"
                "Another person needs to type "
                f"{self.prefix}accept"
            )

        self.ttt_game = {
            "x": player_one,
            "o": player_two,
            "turn": "X",
            "board": [""] * 9,
        }

        self.ttt_pending = None

        return (
            "🎮 TIC-TAC-TOE\n\n"
            f"{player_one} ❌  VS  {player_two} ⭕\n\n"
            f"{self._ttt_render_board()}\n\n"
            f"👉 {player_one}'s turn\n"
            f"Use {self.prefix}move 1-9"
        )

    def tic_tac_toe_move(
        self,
        arguments,
        username,
    ):
        player = self._remember_user(
            username
        )

        if not self.ttt_game:
            return (
                "🎮 No Tic-Tac-Toe game is active.\n"
                f"Type {self.prefix}ttt to start one."
            )

        if not arguments:
            return (
                f"Use {self.prefix}move <1-9>"
            )

        try:
            position = int(arguments[0])
        except (TypeError, ValueError):
            return (
                "⚠️ Move must be a number from 1 to 9."
            )

        if not 1 <= position <= 9:
            return (
                "⚠️ Move must be a number from 1 to 9."
            )

        game = self.ttt_game

        player_key = self._normalize_player(
            player
        )

        if player_key == self._normalize_player(
            game["x"]
        ):
            mark = "X"

        elif player_key == self._normalize_player(
            game["o"]
        ):
            mark = "O"

        else:
            return (
                "👀 You're watching this game.\n"
                f"{game['x']} ❌ VS {game['o']} ⭕"
            )

        if game["turn"] != mark:
            current_name = (
                game["x"]
                if game["turn"] == "X"
                else game["o"]
            )

            return (
                f"⏳ Not your turn.\n"
                f"👉 {current_name}'s turn."
            )

        index = position - 1

        if game["board"][index]:
            return (
                "⚠️ That square is already taken.\n\n"
                f"{self._ttt_render_board()}"
            )

        game["board"][index] = mark

        winner = self._ttt_winner(
            game["board"]
        )

        if winner:
            board_text = self._ttt_render_board(
                game["board"]
            )

            winner_name = (
                game["x"]
                if winner == "X"
                else game["o"]
            )

            self.ttt_game = None

            return (
                "🏆 TIC-TAC-TOE WINNER 🏆\n\n"
                f"{board_text}\n\n"
                f"🎉 {winner_name} wins!"
            )

        if all(game["board"]):
            board_text = self._ttt_render_board(
                game["board"]
            )

            self.ttt_game = None

            return (
                "🤝 TIC-TAC-TOE DRAW\n\n"
                f"{board_text}\n\n"
                "GG!"
            )

        game["turn"] = (
            "O"
            if mark == "X"
            else "X"
        )

        next_name = (
            game["x"]
            if game["turn"] == "X"
            else game["o"]
        )

        return (
            "🎮 TIC-TAC-TOE\n\n"
            f"{self._ttt_render_board()}\n\n"
            f"👉 {next_name}'s turn"
        )

    def tic_tac_toe_board(
        self,
        arguments,
        username,
    ):
        self._remember_user(
            username
        )

        if self.ttt_game:
            current_name = (
                self.ttt_game["x"]
                if self.ttt_game["turn"] == "X"
                else self.ttt_game["o"]
            )

            return (
                "🎮 TIC-TAC-TOE\n\n"
                f"{self.ttt_game['x']} ❌  VS  "
                f"{self.ttt_game['o']} ⭕\n\n"
                f"{self._ttt_render_board()}\n\n"
                f"👉 {current_name}'s turn"
            )

        if self.ttt_pending:
            starter = self.ttt_pending[
                "challenger"
            ]

            return (
                "🎮 TIC-TAC-TOE\n\n"
                f"❌ Player 1: {starter}\n"
                "⭕ Player 2: waiting...\n\n"
                f"👉 Type {self.prefix}accept to join."
            )

        return (
            "🎮 No Tic-Tac-Toe game is active."
        )

    def tic_tac_toe_end(
        self,
        arguments,
        username,
    ):
        player = self._remember_user(
            username
        )

        player_key = self._normalize_player(
            player
        )

        if self.ttt_game:
            allowed = {
                self._normalize_player(
                    self.ttt_game["x"]
                ),
                self._normalize_player(
                    self.ttt_game["o"]
                ),
            }

            if player_key not in allowed:
                return (
                    "⚠️ Only one of the players "
                    "can end this game."
                )

            self.ttt_game = None

            return "🛑 Tic-Tac-Toe ended."

        if self.ttt_pending:
            starter = self.ttt_pending[
                "challenger"
            ]

            if (
                player_key
                !=
                self._normalize_player(starter)
            ):
                return (
                    "⚠️ Only the person who started "
                    "the challenge can cancel it."
                )

            self.ttt_pending = None

            return (
                "🛑 Tic-Tac-Toe challenge cancelled."
            )

        return (
            "🎮 There is no Tic-Tac-Toe game to end."
        )


    # =========================================================
    # FIVE IN A ROW
    # =========================================================

    def five_start(self, arguments, username):
        return self.five_game.start(self._remember_user(username))

    def five_accept(self, arguments, username):
        return self.five_game.accept(self._remember_user(username))

    def drop_command(self, arguments, username):
        """!drop N keeps its Connect Four move; pet options start a manual drop."""
        pet_options = CARD_DROP_FILTERS | {"ticket", *TICKET_TYPES}
        if not arguments or arguments[0].casefold() in pet_options:
            return self.pet_drop_manual(arguments, username)
        return self.five_move(arguments, username)

    def five_move(self, arguments, username):
        if not arguments:
            return f"Use {self.prefix}drop 1-7"
        return self.five_game.move(self._remember_user(username), arguments[0])

    def five_board(self, arguments, username):
        return self.five_game.render()

    def five_end(self, arguments, username):
        return self.five_game.end(self._remember_user(username))

    # =========================================================
    # QUICK PARTY GAMES
    # =========================================================

    def hangman_command(self, arguments, username):
        if not arguments:
            return self.hangman.start(self.prefix)
        if len(arguments) == 1 and arguments[0].casefold() == "end":
            return self.hangman.end()
        return self.hangman.guess(username, " ".join(arguments), self.prefix)

    def hangman_command_clue(self, arguments, username):
        return self.hangman.clue(self.prefix)

    def trivia_start(self, arguments, username):
        return self.party_games.start_trivia()

    def trivia_answer(self, arguments, username):
        return self.party_games.answer(username, " ".join(arguments))

    def guess_start(self, arguments, username):
        return self.party_games.start_guess()

    def guess_answer(self, arguments, username):
        return self.party_games.try_guess(username, arguments[0] if arguments else "")

    def rock_paper_scissors(self, arguments, username):
        return self.party_games.rps(username, arguments[0] if arguments else "")

    def game_scores(self, arguments, username):
        return self.party_games.leaderboard()

    def meme(self, arguments, username):
        return self.social.meme()

    def lock_command(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.is_mod(username):
            return "🔒 Only this room's owner or moderators can lock commands."
        if not arguments:
            return f"Usage: {self.prefix}lock <command>"
        try:
            name = permissions.lock_command(arguments[0], self.commands)
        except ValueError as error:
            return str(error)
        return f"🔒 !{name} is now locked for regular users in this room."

    def unlock_command(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.is_mod(username):
            return "🔒 Only this room's owner or moderators can unlock commands."
        if not arguments:
            return f"Usage: {self.prefix}unlock <command>"
        try:
            name = permissions.unlock_command(arguments[0], self.commands)
        except ValueError as error:
            return str(error)
        return f"🔓 !{name} is now available to regular users in this room."

    def list_locked_commands(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None:
            return "Room permissions are unavailable."
        locked = sorted(permissions.locked_commands)
        return ("🔒 Locked commands: " + ", ".join("!" + v for v in locked)
                if locked else "🔓 No additional commands are locked.")

    def remove_mod(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.owner:
            return "Set the verified room owner in the CrowBot app first."
        if not permissions.is_owner(username):
            return "🔒 Only the registered room owner can remove admins."
        target = " ".join(arguments).strip()
        if not target:
            return f"Usage: {self.prefix}removemod <display name>"
        if target.lstrip("@").casefold() == permissions.owner.casefold():
            return "The room owner cannot be removed."
        return (f"✅ Removed {target} from room admins."
                if permissions.remove_mod(target)
                else "That user is not an appointed admin.")

    def owner_link_help(self, arguments, username):
        return "Owner verification is handled by your room's chat listener."

    def request_mod_help(self, arguments, username):
        return "Use !requestmod in the room to ask the owner for admin access."

    def approve_mod(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.is_owner(username):
            return "🔒 Only the registered room owner can approve admin requests."
        target = " ".join(arguments).strip()
        if not target:
            return f"Usage: {self.prefix}approvemod <display name>"
        key = target.casefold()
        pending = getattr(self, "pending_admin_links", {}).get(key)
        if not pending or time.monotonic() - pending["created_at"] > 900:
            self.pending_admin_links.pop(key, None)
            return (
                "No recent request for " + target +
                ". That user must send " + self.prefix + "requestmod first."
            )
        if pending["username"].casefold() != key:
            return "🔒 The requested display name does not match."
        try:
            added = permissions.add_mod(pending["username"])
        except ValueError as error:
            return "🔒 " + str(error)
        self.pending_admin_links.pop(key, None)
        return (
            ("✅ " + pending["username"] + " is now a room admin."
             if added else "This display name is already a room admin.")
        )

    def whoami(self, arguments, username):
        display = str(getattr(self, "actor_display_name", username) or username)
        account = str(getattr(self, "actor_account_username", "") or "")
        permissions = getattr(self, "room_permissions", None)
        if account:
            role = ("owner" if permissions and permissions.is_owner(account)
                    else "admin" if permissions and
                    " ".join(display.split()).casefold() in permissions.mods
                    else "member")
            return "👤 Chat name: " + display + "\nUsername: @" + account + " | " + role
        role = ("admin" if permissions and
                " ".join(display.split()).casefold() in permissions.mods else "member")
        return "👤 Chat name: " + display + " | " + role

    def list_mods(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.owner:
            return "🔒 Set the verified room owner from the local CrowBot dashboard."
        return ("👑 Room owner: " + permissions.owner +
                "\n🛡️ Room admins: " + (", ".join(permissions.mods.values()) or "None") +
                "\nMembers use !requestmod; the owner uses !approvemod <display name>.")

    def configure_welcome(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.is_mod(username):
            return "🔒 Only the room owner or appointed moderators may change welcomes."
        message = " ".join(arguments).strip()
        if not message:
            return ("👋 Current welcome: " + permissions.welcome +
                    f"\nUse {self.prefix}welcome <text> with {{user}} or {{room}}.")
        if message.casefold() in ("on", "off"):
            permissions.welcome_enabled = message.casefold() == "on"
            permissions.save()
            return "👋 Automatic welcome " + message.upper()
        try:
            permissions.set_welcome(message)
        except ValueError as error:
            return str(error)
        return "✅ Room welcome updated: " + permissions.welcome

    def preview_welcome(self, arguments, username):
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.is_mod(username):
            return "🔒 Room moderators only."
        return permissions.welcome_message(username) or "Welcome is disabled."

    def pet_drop_manual(self, arguments, username):
        """Owner-only, rate-limited manual pet/ticket drop for testing."""
        species = None
        ticket_type = None
        tier = None
        if arguments:
            option = arguments[0].casefold()
            if option in CARD_DROP_FILTERS:
                species = option
                tier = arguments[1].casefold() if len(arguments) > 1 else None
            elif option in {"ticket", *TICKET_TYPES}:
                ticket_type = "random" if option == "ticket" else option
                tier = arguments[1].casefold() if len(arguments) > 1 else None
            else:
                return ("Use !drop [bird|dinosaur|dragon|disney|barbie|kpop], !drop ticket, "
                        "!drop steal|defend|sacrifice [tier], or !drop 1-7.")
        if tier in {"1", "2", "3", "4", "5"}:
            tier = tuple(RARITY_WEIGHT)[int(tier) - 1]
        if tier and tier not in RARITY_WEIGHT:
            return "Use a star rank from 1 to 5."
        if ticket_type == "sacrifice" and tier == "legendary":
            return "Sacrifice Cards are available at 1–4 stars."
        permissions = getattr(self, "room_permissions", None)
        if permissions is None or not permissions.owner:
            return "Set the verified room owner in the CrowBot app first."
        account = getattr(self, "actor_account_username", "")
        if not permissions.is_owner(account):
            return "🔒 Only the verified room owner can manually spawn drops."
        if self.collectibles.expired():
            pass
        if self.collectibles.active is not None:
            return f"🐾 A drop is already active. Type {self.prefix}catch."
        now = time.monotonic()
        if self.last_pet_drop_at is not None and now - self.last_pet_drop_at < 180:
            remaining = int(180 - (now - self.last_pet_drop_at)) + 1
            return f"🐾 Next manual drop available in {remaining}s."
        message = self.collectibles.spawn(species=species, ticket_type=ticket_type, tier=tier)
        if message is None:
            return "No card is available for that collection and tier."
        self.last_pet_drop_at = now
        return message

    def drop_status(self, arguments, username):
        """Current drop and time until this room's next automatic drop."""
        self.collectibles.expired()
        active = self.collectibles.active
        if active:
            remaining = max(0, int(active["deadline"] - self.collectibles.clock()))
            if active["kind"] == "ticket":
                return self.collectibles.render_ticket(active["ticket_type"], active["tier"]) + (
                    f" · {remaining}s left · Type {self.prefix}catch."
                )
            card = active["card"]
            return self.collectibles.render_card(card) + (
                f"\n{remaining}s left · Type {self.prefix}catch."
            )
        if self.next_auto_drop_at is None:
            return "🐾 Automatic creature drops start when CrowBot joins this room."
        remaining = max(0, int(self.next_auto_drop_at - time.monotonic()))
        minutes, seconds = divmod(remaining, 60)
        kind = self.collectibles.next_auto_drop_kind()
        labels = {"creature": "creature", "steal": "Steal Ticket",
                  "defend": "Defense Ticket", "sacrifice": "Sacrifice Card"}
        return (f"🐾 Next {labels[kind]} drop in {minutes}m {seconds}s. "
                "Each drop type follows its own timer.")

    def catch_collectible(self, arguments, username):
        if self.card_player is None:
            return None
        return self.collectibles.catch(self.card_player)

    def show_collection(self, arguments, username):
        if self.card_player is None:
            return None
        collection = arguments[0].casefold() if arguments else None
        if collection in THEMED_COLLECTIONS:
            arguments = arguments[1:]
        else:
            collection = None
        page = arguments[0] if arguments else 1
        return self.collectibles.collection(self.card_player, page, collection=collection, prefix=self.prefix)

    def defend_collectible(self, arguments, username):
        if self.card_player is None:
            return None
        return self.collectibles.defend_card(self.card_player, " ".join(arguments))

    def sacrifice_collectible(self, arguments, username):
        if self.card_player is None:
            return None
        return self.collectibles.sacrifice_cards(self.card_player, arguments)

    def unprotect_collectible(self, arguments, username):
        if self.card_player is None:
            return None
        return self.collectibles.unprotect_card(self.card_player, " ".join(arguments))

    def hidden_card_catalog(self, arguments, username):
        """Owner-only, intentionally unlisted card catalog browser."""
        permissions = getattr(self, "room_permissions", None)
        account = getattr(self, "actor_account_username", "")
        if permissions is None or not permissions.is_owner(account):
            return "🔒 This hidden card catalog is owner-only."

        if not arguments or arguments[0].casefold() != "list":
            return f"Use {self.prefix}c list [page|next|prev|card name]."

        from bot.collectibles import CATALOG

        query = " ".join(arguments[1:]).strip()
        if query and not query.isdecimal() and query.casefold() not in {"next", "prev", "previous"}:
            card = self.collectibles.lookup_card(query)
            if card is None:
                matches = [item for item in CATALOG
                           if query.casefold() in item[1].casefold()
                           or query.casefold() in item[10].casefold()]
                if not matches:
                    return f"No card named '{query}' was found. Use {self.prefix}c list to browse names."
                choices = matches[:10]
                return ("🔎 Matching cards (use the exact name to view):\n" +
                        "\n".join(self.collectibles.render_card(item) for item in choices))
            return self.collectibles.render_card(card)

        key = str(username).casefold()
        pages = getattr(self, "_hidden_catalog_pages", None)
        if pages is None:
            pages = self._hidden_catalog_pages = {}
        page = pages.get(key, 1)
        if query:
            action = query.casefold()
            if action == "next":
                page += 1
            elif action in {"prev", "previous"}:
                page -= 1
            else:
                try:
                    page = int(action)
                except ValueError:
                    return f"Use {self.prefix}c list [page|next|prev|card name]."
        else:
            page = 1
        page_size = 10
        total_pages = (len(CATALOG) + page_size - 1) // page_size
        page = max(1, min(page, total_pages))
        pages[key] = page
        start = (page - 1) * page_size
        rows = CATALOG[start:start + page_size]
        listing = "\n".join(
            self.collectibles.render_card(item) for item in rows
        )
        return (f"🔐 PRIVATE CARD CATALOG · {len(CATALOG)} cards · page {page}/{total_pages}\n"
                f"{listing}\n"
                f"Navigate: {self.prefix}c list next | {self.prefix}c list prev | "
                f"{self.prefix}c list <page>\n"
                f"View a card: {self.prefix}c list <exact card name>")

    def pet_rarities(self, arguments, username):
        from bot.collectibles import CATALOG
        if arguments:
            card = self.collectibles.lookup_card(" ".join(arguments))
            if not card:
                return f"Card not found. Use {self.prefix}rarities <card-id>."
            return self.collectibles.render_card(card)
        odds = " | ".join(f"{rank_stars(tier)} {weight}%" for tier, weight in RARITY_WEIGHT.items())
        return (f"🐾 {len(CATALOG)} collectible cards\n{odds}\n"
                "Tickets have matching tiers. Use !collection <page> to browse.")

    def question(self, arguments, username):
        self._remember_user(username)
        return "💬 QUESTION\n" + self.social.pick("questions", prompts.QUESTIONS)

    def would_you_rather(self, arguments, username):
        self._remember_user(username)
        return "🤔 WOULD YOU RATHER\n" + self.social.pick(
            "would_you_rather", prompts.WOULD_YOU_RATHER
        )

    def never_have_i_ever(self, arguments, username):
        self._remember_user(username)
        return "🙋 NEVER HAVE I EVER\n" + self.social.pick(
            "never_have_i_ever", prompts.NEVER_HAVE_I_EVER
        )

    def magic_eight_ball(self, arguments, username):
        self._remember_user(username)
        question = " ".join(arguments).strip()
        if not question:
            return f"🎱 Ask a question: {self.prefix}8ball <question>"
        answer = self.social.pick("magic_eight_ball", prompts.MAGIC_EIGHT_BALL)
        return f"🎱 {username} asked: {question}\nCrowBot says: {answer}"

    def riddle_start(self, arguments, username):
        self._remember_user(username)
        return self.party_games.start_riddle()

    def riddle_answer(self, arguments, username):
        self._remember_user(username)
        return self.party_games.answer_riddle(username, " ".join(arguments))

    def _card_target(self, display_name):
        player = self.card_players.find_display(display_name)
        if player is None:
            return None, f"{display_name} must chat in this room first."
        return player, None

    def steal_collectible(self, arguments, username):
        """Use the target's display name and card number to transfer one card."""
        if len(arguments) < 2:
            return f"Use {self.prefix}steal @display-name <card-id>."
        if self.card_player is None:
            return None
        display_name = " ".join(arguments[:-1]).strip()
        target, error = self._card_target(display_name)
        if error:
            return error
        return self.collectibles.steal_card(self.card_player, target, arguments[-1])

    def duel_player(self, arguments, username):
        if self.card_player is None:
            return None
        if arguments and arguments[0].casefold() == "accept":
            return self.party_games.accept_duel(self.card_player, self.collectibles)
        if arguments and arguments[0].casefold() == "cancel":
            return self.party_games.cancel_duel(self.card_player)
        name = " ".join(arguments).strip()
        if not name:
            return f"Use {self.prefix}duel @display-name."
        target, error = self._card_target(name)
        if error:
            return error
        return self.party_games.duel(self.card_player, target, self.collectibles)

    def spin_bottle(self, arguments, username):
        """Spin toward one randomly chosen observed room chatter."""
        self._remember_user(username)
        # The sender is a participant, but prefer someone else if possible.
        now = time.monotonic()
        # Chat observation is not a reliable IMVU occupancy signal. Drop
        # inactive participants rather than selecting indefinitely stale names.
        for key, last_seen in list(self.last_seen_users.items()):
            if now - last_seen > self.spin_user_ttl_seconds:
                self.last_seen_users.pop(key, None)
                self.known_users.pop(key, None)
        names = list(self.known_users.values())
        eligible = [name for name in names if name.casefold() != str(username).casefold()]
        if not eligible:
            return "🍾 SPIN THE BOTTLE\nNeed another person to chat before spinning!"
        target = random.choice(eligible)
        question = self.social.pick("questions", prompts.QUESTIONS)
        return f"🍾 SPIN THE BOTTLE\n🌀 Bottle points to @{target}!\n💬 {question}"

    # =========================================================
    # BLACKJACK (IMVU CHAT)
    # =========================================================

    def blackjack(self, arguments, username):
        if len(arguments) > 1:
            return f"Usage: {self.prefix}blackjack [bet]"
        try:
            bet = int(arguments[0]) if arguments else 50
        except (ValueError, TypeError):
            return f"Usage: {self.prefix}blackjack [bet in CrowCoins]"
        return self.blackjack_game.start(username, self.prefix, bet)

    def blackjack_hit(self, arguments, username):
        return self.blackjack_game.hit(username, self.prefix)

    def blackjack_stand(self, arguments, username):
        return self.blackjack_game.stand(username, self.prefix)

    def blackjack_double(self, arguments, username):
        return self.blackjack_game.double(username, self.prefix)

    def blackjack_hand(self, arguments, username):
        return self.blackjack_game.hand(username, self.prefix)

    def blackjack_quit(self, arguments, username):
        return self.blackjack_game.quit(username, self.prefix)

    def blackjack_stats(self, arguments, username):
        return self.blackjack_game.player_stats(username)

    def blackjack_top(self, arguments, username):
        return self.blackjack_game.leaderboard()

    def coins(self, arguments, username):
        return self.coin_wallet.status(username)

    def richlist(self, arguments, username):
        return self.coin_wallet.leaderboard()

    # =========================================================
    # HELP
    # =========================================================

    def ping(self, arguments, username):
        return f"🏓 CrowBot pong in this room, {username}!"

    def help(self, arguments, username):
        """Show one command per line, with detail pages for longer topics."""
        p = self.prefix
        topic = arguments[0].casefold() if arguments else ""
        aliases = {
            "m": "music", "g": "games", "f": "fun", "sys": "system",
            "pet": "cards", "pets": "cards", "p": "cards", "c4": "connect4",
            "ttt": "tictactoe", "quiz": "trivia",
        }
        topic = aliases.get(topic, topic)
        menus = {
            "": (
                "🐦 CROWBOT", "",
                "help music · Music and queue",
                "help games · Games",
                "help cards · Cards and collections",
                "help fun · Party commands",
                "help system · Room and admin tools",
            ),
            "music": (
                "🎵 MUSIC", "",
                "p <song or URL> · Request a song",
                "ytsearch <query> · Search YouTube",
                "q · Show the queue",
                "np · Show the current song",
                "djstatus · Show the current DJ state", "",
                "help playback · Playback controls",
                "help dj · AutoDJ controls",
            ),
            "playback": (
                "🎵 PLAYBACK · ROOM ADMINS", "",
                "s · Skip the current song",
                "pa · Pause playback",
                "r · Resume playback",
                "stop · Stop music and autoplay",
                "rm <queue number> · Remove a song",
                "clear · Clear the queue",
            ),
            "dj": (
                "🎧 AUTODJ · ROOM ADMINS", "",
                "dj <artist> · Play an artist continuously",
                "dj off · Disable DJ mode",
                "autoplay <on|off|status> · Manage autoplay",
                "language <name|match|off> · Set language",
            ),
            "games": (
                "🎮 GAMES", "",
                "help connect4 · Connect Four",
                "help tictactoe · Tic-tac-toe",
                "help trivia · Trivia, riddles and number guessing",
                "help arena · Card duels",
                "help hangman · Hangman", "",
                "rps <rock|paper|scissors> · Play RPS",
                "spin · Pick an active player",
                "top · Show game scores",
            ),
            "connect4": (
                "🎮 CONNECT FOUR", "",
                "c4 · Start a challenge",
                "join · Join the waiting game",
                "drop <1–7> · Drop a piece",
                "board · Show the board",
                "end4 · End the game",
            ),
            "tictactoe": (
                "🎮 TIC-TAC-TOE", "",
                "ttt · Start a challenge",
                "accept · Join the waiting game",
                "move <1–9> · Place your mark",
                "tttboard · Show the board",
                "tttend · End the game",
            ),
            "trivia": (
                "🧩 TRIVIA, RIDDLES & NUMBERS", "",
                "quiz · Start trivia",
                "a <answer> · Answer trivia", "",
                "riddle · Start a riddle",
                "ra <answer> · Answer the riddle", "",
                "guess · Start a number round",
                "g <number> · Make a guess",
            ),
            "hangman": (
                "🎯 HANGMAN", "",
                "hangman · Start or show the room round",
                "hm <letter or word> · Make a guess",
                "clue · Reveal the next clue",
                "hangman end · End the room round",
            ),
            "arena": (
                "⚔️ CARD ARENA", "",
                "duel @display-name · Challenge a player",
                "duel accept · Accept a challenge",
                "duel cancel · Cancel a challenge",
            ),
            "cards": (
                "🎴 CARDS & COLLECTIONS", "",
                "drops · Check the active or next drop",
                "catch · Claim the active drop",
                "collection [page] · Browse your cards",
                "collection <disney|barbie|kpop> [page]",
                "rarities [card-id] · Check rank or odds", "",
                "help tickets · Steal, protect or sacrifice cards",
            ),
            "tickets": (
                "🎟 TICKETS", "",
                "steal @display-name <card-id> · Steal",
                "defend <card-id> · Protect one copy",
                "unprotect <card-id> · Remove one shield",
                "sacrifice <2–3 card IDs> · Reroll or upgrade cards",
            ),
            "fun": (
                "🎭 PARTY & FUN", "",
                "tod [name] · Truth or dare",
                "truth [name] · Truth",
                "dare [name] · Dare", "",
                "wyr · Would you rather",
                "nhie · Never have I ever",
                "8ball <question> · Ask the magic 8-ball",
                "roast [name] · Playful roast",
                "j · Tell a joke",
                "meme · Share a meme",
                "question · Icebreaker",
                "fun · Dedicated fun-action menu",
                "mood · CrowBot's current mood",
            ),
            "system": (
                "⚙️ ROOM TOOLS", "",
                "ping · Check if CrowBot responds",
                "whoami · Check your room role",
                "mods · List room admins",
                "requestmod · Request admin access",
                "locks · List restricted commands", "",
                "help admin · Admin controls",
                "help owner · Owner controls",
            ),
            "admin": (
                "🛡️ ROOM ADMIN", "",
                "lock <command> · Restrict a command",
                "unlock <command> · Reopen a command",
                "welcome <text> · Set the room greeting",
                "welcome <on|off> · Toggle the greeting",
                "welcometest · Preview the greeting",
            ),
            "owner": (
                "🔑 ROOM OWNER", "",
                "linkowner · Request account verification",
                "approvemod <display name> · Approve an admin",
                "removemod <display name> · Remove an admin", "",
                "petdrop <disney|barbie|kpop> [1–5]",
                "petdrop <steal|defend|sacrifice> [1–5]",
            ),
        }
        if topic not in menus:
            return f"Help topic not found. Type {p}help for the menu."
        title, *commands = menus[topic]
        lines = [title, *(p + command if command else "" for command in commands)]
        if topic == "tickets":
            lines.extend((
                "",
                "Use a ticket with the same stars as the card.",
                "A shield blocks one steal, then breaks. The Steal Ticket is spent.",
                "Target must have chatted in the last 5 minutes.",
                "Sacrifice two for the same rarity or three for the next tier.",
            ))
        return "\n".join(lines)
