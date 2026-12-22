"""Telegram long polling for a single private owner chat."""
from __future__ import annotations

import threading

import requests
from PySide6.QtCore import QObject, Signal


class TelegramBridge(QObject):
    message_received = Signal(object, str)
    error = Signal(str)
    _received = Signal(object, object, str)

    def __init__(self, settings) -> None:
        super().__init__()
        self.settings = settings
        self._stop = threading.Event()
        self._thread = None
        self._offsets = {}
        self._received.connect(self._forward)

    def _credentials(self):
        if not self.settings.get("telegram_enabled", False):
            return None
        token = str(self.settings.get("telegram_bot_token", "")).strip()
        owner = str(self.settings.get("telegram_owner_id", "")).strip()
        if token and owner.isascii() and owner.isdigit() and int(owner) > 0:
            return token, int(owner)
        return None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._poll, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @staticmethod
    def _api(token, method, payload):
        reply = requests.post(f"https://api.telegram.org/bot{token}/{method}",
                              json=payload, timeout=(5, 13), allow_redirects=False)
        reply.raise_for_status()
        data = reply.json()
        if not data.get("ok"):
            raise ValueError("Telegram API error")
        return data["result"]

    def _forward(self, credentials, owner, text):
        if credentials == self._credentials() and not self._stop.is_set():
            self.message_received.emit(owner, text)

    def _poll(self) -> None:
        while not self._stop.is_set():
            credentials = self._credentials()
            if not credentials:
                self._stop.wait(0.5)
                continue
            token, owner = credentials
            try:
                updates = self._api(token, "getUpdates", {
                    "offset": self._offsets.get(token, 0), "timeout": 8, "allowed_updates": ["message"]})
                for update in updates:
                    self._offsets[token] = max(self._offsets.get(token, 0), int(update["update_id"]) + 1)
                    msg = update.get("message") or {}
                    chat = msg.get("chat") or {}
                    sender = msg.get("from") or {}
                    text = msg.get("text")
                    if (isinstance(text, str) and text.strip() and not sender.get("is_bot")
                            and sender.get("id") == owner and chat.get("id") == owner
                            and chat.get("type") == "private"):
                        self._received.emit(credentials, owner, text)
            except Exception:
                if not self._stop.is_set() and credentials == self._credentials():
                    self.error.emit("Telegram: не удалось получить сообщения. Проверьте сеть и токен бота.")
                self._stop.wait(4)

    def send_async(self, owner, text) -> None:
        credentials = self._credentials()
        if not credentials or owner != credentials[1]:
            self.error.emit("Telegram: ответ не отправлен, настройки бота изменились.")
            return

        def send():
            try:
                if credentials != self._credentials():
                    raise ValueError
                self._api(credentials[0], "sendMessage", {"chat_id": owner, "text": text[:4000]})
            except Exception:
                self.error.emit("Telegram: не удалось отправить ответ. Проверьте сеть и токен бота.")

        threading.Thread(target=send, daemon=True).start()
