# -*- coding: utf-8 -*-
"""Command catalog: loading, persistence, fuzzy matching, editing."""
from __future__ import annotations

import json
import re
import uuid
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

from .settings import DATA_DIR, seed_commands_file, SettingsError, read_object, write_json

_SPLIT_RE = re.compile(r"[;,/|]")
_NORM_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")
_WAKE_RE = re.compile(r"^\s*(джарвис про|jarvis pro|джарвис|jarvis)\b[\s,.:!-]*", re.IGNORECASE)

_GREETING_RE = re.compile(
    r"^(?:доброе утро|добрый день|добрый вечер|здравствуйте|привет)"
    r"(?: (?:джарвис про|jarvis pro|джарвис|jarvis))? "
)


def normalize(text: str) -> str:
    text = (text or "").lower().replace("ё", "е")
    text = _NORM_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    return text


def strip_wake(text: str) -> str:
    return _WAKE_RE.sub("", text).strip()


def phrase_variants(phrase: str) -> list[str]:
    out: list[str] = []
    raw = strip_wake(phrase or "")
    for chunk in _SPLIT_RE.split(raw):
        n = normalize(chunk)
        if n:
            out.append(n)
    whole = normalize(raw)
    if whole and whole not in out:
        out.append(whole)
    return out


class Command:
    __slots__ = ("data", "location", "_variants", "_variant_tokens")

    def __init__(self, data: dict[str, Any], location: str) -> None:
        self.data = data
        self.location = location
        self._variants: list[str] | None = None
        self._variant_tokens: list[set[str]] = []

    # convenience
    @property
    def id(self) -> str:
        return str(self.data.get("id", ""))

    @property
    def name(self) -> str:
        return str(self.data.get("name", ""))

    @property
    def phrase(self) -> str:
        return str(self.data.get("phrase", ""))

    @property
    def enabled(self) -> bool:
        return bool(self.data.get("enabled", True))

    @property
    def actions(self) -> list[dict[str, Any]]:
        return list(self.data.get("actions") or [])

    def variants(self) -> list[str]:
        if self._variants is None:
            v = phrase_variants(self.phrase)
            extra = str(self.data.get("optional_phrase") or "")
            if extra:
                v += phrase_variants(extra)
            self._variants = v
            self._variant_tokens = [set(x.split()) for x in v]
        return self._variants

    def score(self, query: str) -> float:
        q = normalize(query)
        if not q:
            return 0.0
        best = 0.0
        q_tokens = set(q.split())
        for variant, v_tokens in zip(self.variants(), self._variant_tokens):
            if not variant:
                continue
            if variant == q:
                return 1.0
            # A single-word trigger (e.g. "музыка" or "вк") may match
            # only with harmless filler, never inside a different request.
            fillers = {"пожалуйста", "открой", "открыть", "запусти", "запустить", "зайди", "мне"}
            if len(v_tokens) == 1 and q_tokens - v_tokens - fillers:
                continue
            if f" {variant} " in f" {q} ":
                best = max(best, 0.9 + 0.1 * len(variant) / max(len(q), 1))
                continue
            if v_tokens and v_tokens <= q_tokens:
                best = max(best, 0.88)
                continue
            if v_tokens:
                # ordered subsequence: the trigger words appear in order with
                # filler words between them ("открой пожалуйста ютуб")
                q_seq = q.split()
                it = iter(q_seq)
                if all(tok in it for tok in variant.split()):
                    best = max(best, 0.86)
                    continue
            if not v_tokens:
                continue
            overlap = len(q_tokens & v_tokens)
            if overlap == 0:
                continue
            union = len(q_tokens | v_tokens)
            similarity = SequenceMatcher(None, q, variant).ratio()
            jaccard = overlap / union
            # Both signals must agree before a fuzzy hit is allowed: a single
            # shared word is not enough to fire a command.
            if similarity < 0.62 or jaccard < 0.34:
                continue
            best = max(best, 0.55 * similarity + 0.45 * jaccard)
        return best


class CommandStore:
    def __init__(self) -> None:
        self.path: Path = seed_commands_file()
        self.location_order: list[str] = []
        self._commands: dict[str, list[Command]] = {}
        self._flat: list[Command] = []
        self.meta: dict[str, Any] = {}
        self.load()

    # -- io ---------------------------------------------------------------
    def load(self) -> None:
        try:
            data = read_object(self.path)
            self._validate(data)
        except (OSError, ValueError, TypeError, AttributeError):
            raise SettingsError(f"Не удалось прочитать каталог команд: {self.path}. Исходный файл сохранён.") from None
        self.meta = data
        self._commands = {}
        self._flat = []

        # Seed base commands for anything the user catalog is missing.
        merged: dict[str, Command] = {}
        for payload in (read_object(DATA_DIR / "jarvis_commands_base.json"), data):
            for loc, items in (payload.get("commands") or {}).items():
                for item in items:
                    merged[str(item.get("id", ""))] = Command(item, loc)
                    merged[str(item.get("id", ""))].data.setdefault("location", loc)

        # Deleted bundled commands must not reappear on the next load.
        deleted = set(map(str, data.get("deleted_command_ids") or []))
        for command_id in deleted:
            merged.pop(command_id, None)
        order = list(data.get("location_order") or [])
        for c in merged.values():
            loc = str(c.data.get("location") or c.location)
            if loc not in self._commands:
                self._commands[loc] = []
                if loc not in order:
                    order.append(loc)
            self._commands[loc].append(c)
            self._flat.append(c)
        if not order:
            order = sorted(self._commands)
        self.location_order = order
        self.meta["location_order"] = order

    def save(self) -> None:
        payload = dict(self.meta)
        payload["commands"] = {
            loc: [c.data for c in items] for loc, items in self._commands.items()
        }
        payload["location_order"] = self.location_order
        payload.setdefault("version", 1)
        try:
            write_json(self.path, payload)
        except SettingsError:
            self.load()
            raise

    @staticmethod
    def _validate(payload: dict) -> None:
        groups = payload.get("commands", {})
        if not isinstance(groups, dict):
            raise ValueError("Некорректный каталог")
        for items in groups.values():
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                raise ValueError("Некорректный список команд")

    # -- access -----------------------------------------------------------
    def all_commands(self) -> list[Command]:
        return list(self._flat)

    def enabled_commands(self) -> list[Command]:
        return [c for c in self._flat if c.enabled]

    def by_location(self, location: str) -> list[Command]:
        return list(self._commands.get(location, []))

    def total(self) -> int:
        return len(self._flat)

    def find(self, command_id: str) -> Command | None:
        for c in self._flat:
            if c.id == command_id:
                return c
        return None

    def search(self, text: str, location: str | None = None) -> list[Command]:
        q = normalize(text)
        pool = self.by_location(location) if location else self._flat
        if not q:
            return pool
        return [c for c in pool if q in normalize(c.name) or q in normalize(c.phrase)]

    # -- matching ---------------------------------------------------------
    @staticmethod
    def _find_exact(text: str, enabled: list[Command]) -> tuple[Command | None, str]:
        q = normalize(strip_wake(text))
        music_phrases = {
            "музыка", "открой музыку", "открыть музыку", "включи музыку", "включить музыку",
            "запусти музыку", "запустить музыку", "поставь музыку", "поставить музыку",
            "воспроизведи музыку", "воспроизвести музыку",
        }
        # The shipped Yandex command used to own generic phrases, including in saved catalogs.
        without_greeting = _GREETING_RE.sub("", q)
        for phrase in dict.fromkeys((q, without_greeting)):
            generic_music = phrase.removeprefix("пожалуйста ").removesuffix(" пожалуйста") in music_phrases
            for cmd in enabled:
                if generic_music and cmd.id == "2044" and any(
                    action.get("id") == "catalog_open" and action.get("value") == "yandex-music"
                    for action in cmd.actions
                ):
                    continue
                if phrase and phrase in cmd.variants():
                    return cmd, phrase
            if generic_music:
                return Command({"id": "builtin-music-play", "name": "Включить музыку",
                                "phrase": text, "enabled": True,
                                "actions": [{"id": "music_play", "value": ""}]}, "Музыка"), phrase
        q = without_greeting or q
        # A generic request must never fuzzy-match a browser-specific command.
        # In particular, "открой браузер" previously selected Microsoft Edge.
        browser_phrases = {
            "открой браузер", "открыть браузер", "запусти браузер", "запустить браузер",
            "включи браузер", "включить браузер", "открой пожалуйста браузер",
            "открой браузер пожалуйста", "запусти пожалуйста браузер",
        }
        if q in browser_phrases:
            return Command({"id": "builtin-default-browser", "name": "Открыть браузер по умолчанию",
                            "phrase": text, "enabled": True,
                            "actions": [{"id": "browser_open_default", "value": ""}]}, "Браузер"), q
        # Explicit aliases for common media requests. Exact user/catalog
        # phrases above retain priority, including user-created overrides.
        media_aliases = {
            "media_next": ("Следующий трек", {
                "следующая песня", "следующую песню", "следующий трек", "следующая музыка",
                "включи следующую песню", "включи следующий трек", "переключи на следующую песню",
                "переключи на следующий трек", "переключи песню", "следующий трек пожалуйста",
            }),
            "media_previous": ("Предыдущий трек", {
                "предыдущая песня", "предыдущую песню", "предыдущий трек",
                "включи предыдущую песню", "включи предыдущий трек", "верни предыдущий трек",
            }),
            "media_stop": ("Остановить музыку", {
                "останови музыку", "остановить музыку", "останови песню", "останови трек",
                "стоп музыка", "стоп музыку", "выключи музыку", "выключить музыку",
                "останови воспроизведение музыки", "останови пожалуйста музыку",
            }),
            "media_play_pause": ("Пауза / воспроизведение", {
                "поставь музыку на паузу", "пауза музыка", "пауза музыки",
                "поставь песню на паузу", "пауза",
            }),
        }
        for action_id, (name, phrases) in media_aliases.items():
            if q in phrases:
                return Command({"id": "builtin-" + action_id, "name": name,
                                "phrase": text, "enabled": True,
                                "actions": [{"id": action_id, "value": ""}]}, "Музыка"), q
        return None, q

    def match_spoken_command(self, text: str) -> Command | None:
        """Match an exact voice command safe to dispatch from a partial transcript."""
        enabled = self.enabled_commands()
        command, phrase = self._find_exact(text, enabled)
        if command is None:
            return None
        prefix = phrase + " "
        if any(any(variant.startswith(prefix) for variant in other.variants())
               for other in enabled if other.id != command.id and other.actions != command.actions):
            return None
        return command

    def match(self, text: str, threshold: float = 0.55) -> tuple[Command | None, float]:
        enabled = self.enabled_commands()
        exact, query = self._find_exact(text, enabled)
        if exact is not None:
            return exact, 1.0
        if re.match(r"^(?:(?:расскажи|объясни|подскажи|покажи)(?: мне)? )?как ", query):
            return None, 0.0
        best: Command | None = None
        best_score = 0.0
        for cmd in enabled:
            s = cmd.score(text)
            if s > best_score:
                best, best_score = cmd, s
                if s >= 0.999:
                    break
        if best is None or best_score < threshold:
            return None, best_score
        return best, best_score

    # -- editing ----------------------------------------------------------
    def set_enabled(self, command_id: str, enabled: bool) -> None:
        cmd = self.find(command_id)
        if cmd:
            cmd.data["enabled"] = bool(enabled)
            self.save()

    def add(self, location: str, data: dict[str, Any]) -> Command:
        data.setdefault("id", uuid.uuid4().hex[:12])
        data.setdefault("enabled", True)
        data.setdefault("phrase", "")
        data.setdefault("name", "")
        data.setdefault("actions", [])
        data["location"] = location
        self.meta["deleted_command_ids"] = [x for x in self.meta.get("deleted_command_ids", [])
                                             if str(x) != str(data["id"])]
        cmd = Command(data, location)
        self._commands.setdefault(location, []).append(cmd)
        if location not in self.location_order:
            self.location_order.append(location)
        self._flat.append(cmd)
        self.save()
        return cmd

    def update(self, command_id: str, data: dict[str, Any], location: str) -> None:
        cmd = self.find(command_id)
        if not cmd:
            return
        old_loc = str(cmd.data.get("location") or cmd.location)
        cmd.data.update(data)
        cmd.data["location"] = location
        cmd.location = location
        cmd._variants = None
        cmd._variant_tokens = []
        if location != old_loc:
            self._commands.get(old_loc, []).remove(cmd)
            self._commands.setdefault(location, []).append(cmd)
            if location not in self.location_order:
                self.location_order.append(location)
        self.save()

    def delete(self, command_id: str) -> None:
        cmd = self.find(command_id)
        if not cmd:
            return
        loc = str(cmd.data.get("location") or cmd.location)
        if cmd in self._commands.get(loc, []):
            self._commands[loc].remove(cmd)
        if cmd in self._flat:
            self._flat.remove(cmd)
        deleted = self.meta.setdefault("deleted_command_ids", [])
        if str(command_id) not in {str(x) for x in deleted}:
            deleted.append(str(command_id))
        self.save()

    def import_commands(self, payload: dict[str, Any]) -> int:
        self._validate(payload)
        added = 0
        for loc, items in payload.get("commands", {}).items():
            for item in items:
                existing = self.find(str(item.get("id", "")))
                if existing:
                    self.update(existing.id, dict(item), loc)
                else:
                    self.add(loc, dict(item))
                added += 1
        return added
