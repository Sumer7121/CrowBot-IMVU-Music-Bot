"""Optional, mention-triggered OpenAI chat replies for CrowBot."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque

from PySide6.QtCore import QObject, QThread, Signal


class ConversationWorker(QThread):
    answered = Signal(str, str, str)
    failed = Signal(str, str)

    def __init__(self, username, message, history, api_key, model, parent=None):
        super().__init__(parent)
        self.username = username
        self.message = message
        self.history = history
        self.api_key = api_key
        self.model = model

    def run(self):
        try:
            inputs = list(self.history)
            inputs.append({"role": "user", "content": self.message})
            payload = {
                "model": self.model,
                "instructions": (
                    "You are CrowBot, a warm, playful, concise IMVU room companion. "
                    "Speak naturally, remember the recent chat turns provided, and "
                    "keep replies under 240 characters. Be kind; jokes and teasing "
                    "must stay light. You cannot control IMVU avatars, remove users, "
                    "or perform physical actions. Do not claim that you did."
                ),
                "input": inputs,
                "max_output_tokens": 120,
            }
            request = urllib.request.Request(
                "https://api.openai.com/v1/responses",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))

            answer = str(result.get("output_text") or "").strip()
            if not answer:
                chunks = []
                for item in result.get("output", []):
                    if item.get("type") != "message":
                        continue
                    for part in item.get("content", []):
                        if part.get("type") == "output_text":
                            chunks.append(part.get("text", ""))
                answer = " ".join(chunks).strip()
            if not answer:
                raise RuntimeError("The chat model returned an empty reply.")
            answer = re.sub(r"\s+", " ", answer).strip()
            self.answered.emit(self.username, self.message, answer[:480])
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError) as error:
            self.failed.emit(self.username, str(error)[:240])
        except Exception as error:
            self.failed.emit(self.username, str(error)[:240])


class ConversationAssistant(QObject):
    """Responds only when the bot is addressed; history is private to this room."""

    response_ready = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.model = os.getenv("CROWBOT_CHAT_MODEL", "gpt-4.1-mini").strip()
        self._history = defaultdict(lambda: deque(maxlen=8))
        self._last_request = {}
        self._workers = set()
        self._lock = threading.Lock()
        self._recent_bot_replies = deque(maxlen=8)
        self._inflight = set()

    @staticmethod
    def _addressed_text(message):
        text = str(message or "").strip()
        match = re.match(r"^(?:@?crowbot|@?crow)(?:\s*[,!:;-]\s*|\s+)(.*)$", text, re.I)
        return (match.group(1).strip() if match else None)

    def handle_message(self, message, username):
        text = self._addressed_text(message)
        if text is None or not text:
            return None
        if not self.api_key:
            return (
                "I’m listening, but my AI chat isn’t configured yet. "
                "The bot owner needs to set OPENAI_API_KEY on the computer running CrowBot."
            )

        sender = str(username or "Someone").strip() or "Someone"
        key = sender.casefold()
        now = time.monotonic()
        with self._lock:
            if str(message).strip().casefold() in self._recent_bot_replies:
                return None
            previous = self._last_request.get(key)
            if previous is not None and now - previous < 5:
                return None
            self._last_request[key] = now
            history = list(self._history[key])
        with self._lock:
            if key in self._inflight:
                return None
            self._inflight.add(key)
        worker = ConversationWorker(
            sender, text[:600], history, self.api_key, self.model, self
        )
        worker.answered.connect(self._on_answered)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(lambda w=worker: self._cleanup(w))
        worker.finished.connect(worker.deleteLater)
        self._workers.add(worker)
        worker.start()
        return None

    def _on_answered(self, username, question, answer):
        key = str(username).casefold()
        with self._lock:
            self._history[key].append({"role": "user", "content": question})
            self._history[key].append({"role": "assistant", "content": answer})
            self._recent_bot_replies.append(answer.casefold())
        self.response_ready.emit(username, answer)

    def _on_failed(self, username, detail):
        self.response_ready.emit(
            username,
            "I couldn't think of a reply just now. Check CrowBot's AI chat connection."
        )

    def _cleanup(self, worker):
        with self._lock:
            self._inflight.discard(str(worker.username).casefold())
        self._workers.discard(worker)
