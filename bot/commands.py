from urllib.parse import urlparse
import random

from PySide6.QtCore import QObject, QThread, Signal, Slot

from bot.blackjack import Blackjack
from bot.coins import CoinWallet
from bot.conversation import ConversationAssistant
from bot.fun_actions import FunActions
from database.users import UserManager
from music.resolver import MusicResolver
from music.youtube_owned import YouTubeOwnedProvider


# =============================================================
# BACKGROUND MUSIC RESOLVER
# =============================================================

class MusicResolveWorker(QThread):

    resolved = Signal(str, str, object)
    failed = Signal(str, str, str)

    def __init__(
        self,
        resolver,
        query,
        username,
        parent=None,
    ):
        super().__init__(parent)

        self.resolver = resolver
        self.query = str(query or "").strip()
        self.username = str(username or "").strip()

    def run(self):

        try:
            print()
            print(
                "BACKGROUND MUSIC: "
                f"Preparing '{self.query}' "
                f"for {self.username}..."
            )

            result = self.resolver.resolve(
                self.query,
                requested_by=self.username,
            )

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
        self.conversation = ConversationAssistant()

        # -----------------------------------------------------
        # UNIFIED MUSIC RESOLVER
        # -----------------------------------------------------

        self.music_resolver = MusicResolver(
            timeout=10,
        )

        # -----------------------------------------------------
        # YOUTUBE SEARCH PROVIDER
        # -----------------------------------------------------

        self.youtube_search = YouTubeOwnedProvider()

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

        # -----------------------------------------------------
        # COMMANDS
        # -----------------------------------------------------

        self.commands = {
            "play": self.play,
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

            # Playful actions (chat-only; no moderation behavior)
            "slap": self.fun_actions.slap,
            "slapp": self.fun_actions.slap,
            "thro": self.fun_actions.throw,
            "throw": self.fun_actions.throw,
            "kick": self.fun_actions.kick,
            "fun": self.fun_actions.help,
            "oven": self.fun_actions.oven,
            "industrialoven": self.fun_actions.oven,
            "industrial-oven": self.fun_actions.oven,
            "smash": self.fun_actions.smash,
            "yeet": self.fun_actions.yeet,
            "bonk": self.fun_actions.bonk,
            "hug": self.fun_actions.hug,
            "highfive": self.fun_actions.highfive,
            "flirt": self.conversation.flirt,
            "romance": self.conversation.romance,
            "mood": self.conversation.mood_response,

            # Tic-Tac-Toe
            "ttt": self.tic_tac_toe,
            "accept": self.accept_tic_tac_toe,
            "move": self.tic_tac_toe_move,
            "tttboard": self.tic_tac_toe_board,
            "tttend": self.tic_tac_toe_end,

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

        # -----------------------------------------------------
        # OBSERVED IMVU USERS
        # -----------------------------------------------------

        # CrowBot learns real IMVU usernames as users send
        # messages/commands during the current bot session.
        #
        # key   = lowercase username
        # value = original IMVU username/capitalization
        self.known_users = {}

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
    ):

        if not message:
            return "Empty command."

        message = message.strip()

        if not message.startswith(
            self.prefix
        ):
            # Respond conversationally only when someone addresses CrowBot.
            return self.conversation.handle_message(
                message,
                username,
            )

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
        return self.commands[command](
            arguments,
            username,
        )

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

        if self.is_valid_url(
            first_argument
        ):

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
    ):
        """
        Add a music request to the FIFO preparation queue.

        Only one MusicResolveWorker is allowed to run at a time.
        """

        request = {
            "query": str(query or "").strip(),
            "username": str(username or "").strip(),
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

        if self.active_music_worker is not None:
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
        )

        self.active_music_worker = worker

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

        try:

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
    # YOUTUBE SEARCH
    # =========================================================

    def ytsearch(
        self,
        arguments,
        username,
    ):

        query = " ".join(
            arguments
        ).strip()

        if not query:

            return (
                f"Usage: "
                f"{self.prefix}ytsearch "
                "<song or artist>"
            )

        print()
        print(
            "IMVU YTSEARCH: "
            f"{username}: {query}"
        )

        try:

            results = (
                self.youtube_search
                .search_candidates(
                    query,
                    limit=5,
                )
            )

        except Exception as error:

            print(
                "IMVU YTSEARCH ERROR: "
                f"{error}"
            )

            return (
                "YouTube search failed: "
                f"{error}"
            )

        if not results:

            return (
                "No YouTube results "
                f"found for: {query}"
            )

        lines = [
            f"YouTube results for "
            f"{query}:"
        ]

        for number, result in enumerate(
            results[:3],
            start=1,
        ):

            title = result.get(
                "title",
                "Unknown",
            )

            channel = result.get(
                "channel",
                "Unknown",
            )

            video_id = result.get(
                "id",
                "",
            )

            lines.append(
                f"{number}. {title} "
                f"- {channel} "
                f"[{video_id}]"
            )

        return "\n".join(
            lines
        )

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

        self.music_controller.stop()

        return "Music stopped."

    # =========================================================
    # CLEAR
    # =========================================================

    def clear(
        self,
        arguments,
        username,
    ):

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

        self.known_users[
            value.lower()
        ] = value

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

    def joke(
        self,
        arguments,
        username,
    ):

        self._remember_user(
            username
        )

        return (
            "😂 JOKE\n"
            f"{random.choice(self.jokes)}"
        )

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

        roast_text = random.choice(
            self.roasts
        ).format(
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
            )
        )

        if error:
            return error

        prompt = random.choice(
            self.truths
        )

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
            )
        )

        if error:
            return error

        prompt = random.choice(
            self.dares
        )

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

        self._remember_user(
            username
        )

        if random.choice(
            (True, False)
        ):

            return self.truth(
                arguments,
                username,
            )

        return self.dare(
            arguments,
            username,
        )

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

    def help(
        self,
        arguments,
        username,
    ):
        return (
            "CROWBOT COMMANDS\n"
            f"{self.prefix}play <song/artist or URL> | "
            f"{self.prefix}queue | "
            f"{self.prefix}nowplaying | "
            f"{self.prefix}skip\n"
            f"{self.prefix}pause | "
            f"{self.prefix}resume | "
            f"{self.prefix}stop | "
            f"{self.prefix}remove <number> | "
            f"{self.prefix}clear\n"
            f"{self.prefix}joke | "
            f"{self.prefix}roast [username] | "
            f"{self.prefix}truth | "
            f"{self.prefix}dare | "
            f"{self.prefix}tod\n"
            f"{self.prefix}ttt | "
            f"{self.prefix}accept | "
            f"{self.prefix}move <1-9> | "
            f"{self.prefix}tttboard | "
            f"{self.prefix}tttend\n"
            f"{self.prefix}blackjack | "
            f"{self.prefix}hit | "
            f"{self.prefix}stand | "
            f"{self.prefix}double | "
            f"{self.prefix}bjhand | "
            f"{self.prefix}bjquit | "
            f"{self.prefix}bjstats | "
            f"{self.prefix}bjtop | "
            f"{self.prefix}coins | "
            f"{self.prefix}richlist | "
            f"{self.prefix}fun | "
            f"{self.prefix}slap <name> | "
            f"{self.prefix}thro <name> | "
            f"{self.prefix}kick <name>\n"
            "Address CrowBot directly to chat, or wait for an occasional room-banter comment."
        )

