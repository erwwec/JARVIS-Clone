"""Build a Telegram support draft from explicitly recorded app events."""
from collections import deque
from datetime import datetime
from urllib.parse import urlencode

from .build_info import ACTIVATION_BOT, VERSION


class SupportLog:
    def __init__(self):
        self.events = deque(maxlen=10)
        self.record("startup", "ok")

    def record(self, component, result):
        self.events.append(f"{datetime.now():%H:%M:%S} {component} {result}")

    def draft(self):
        return "\n".join((
            "/report Опишите проблему здесь",
            "",
            f"JARVIS {VERSION} | Windows",
            *self.events,
        ))


def telegram_report_urls(draft):
    return (
        "tg://resolve?" + urlencode({"domain": ACTIVATION_BOT, "text": draft}),
        f"https://t.me/{ACTIVATION_BOT}?" + urlencode({"text": draft}),
    )
