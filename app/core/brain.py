# -*- coding: utf-8 -*-
"""Local intent brain + optional online provider bridge."""
from __future__ import annotations

import json
import random
import re
import subprocess
import threading
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

import requests

from .commands import normalize
from .settings import DATA_DIR, Settings, SettingsError, appdata_dir, atomic_write, write_json
from . import codex_install, free_llm


class IntentBrain:
    def __init__(self) -> None:
        self.intents: list[dict[str, Any]] = []
        path = DATA_DIR / "brain_corpus.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.intents = payload.get("intents", [])
        except (OSError, ValueError):
            self.intents = []
        self._cache: list[tuple[dict[str, Any], list[str]]] = [
            (it, [normalize(e) for e in it.get("examples", [])]) for it in self.intents
        ]

    def respond(self, text: str) -> str | None:
        q = normalize(text)
        if not q:
            return None
        best: dict[str, Any] | None = None
        best_score = 0.0
        for intent, examples in self._cache:
            for ex in examples:
                if not ex:
                    continue
                q_words, ex_words = set(q.split()), set(ex.split())
                # Character similarity alone confuses unrelated requests.
                # Require meaningful whole-word overlap before considering it.
                overlap = len(q_words & ex_words)
                if not overlap or overlap / max(len(q_words), len(ex_words)) < 0.6:
                    continue
                score = SequenceMatcher(None, q, ex).ratio()
                if f" {ex} " in f" {q} ":
                    score = min(1.0, score + 0.2)
                if score > best_score:
                    best, best_score = intent, score
        if best and best_score >= 0.78:
            responses = best.get("responses") or []
            if responses:
                return random.choice(responses)
        return None


class History:
    def __init__(self) -> None:
        self.path = appdata_dir() / "chat_history.json"
        self.active = ""
        self.chats: list[dict[str, Any]] = []
        self.recovery_notice = ""
        self._committed = None
        self.load()

    def load(self) -> None:
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            self.new_chat()
            return
        except OSError:
            raise SettingsError(f"Не удалось прочитать историю чатов: {self.path}") from None
        try:
            data = json.loads(raw)
            chats = data["chats"]
            if (not isinstance(chats, list) or
                    any(not isinstance(c.get("id"), str) or
                        not isinstance(c.get("events", []), list) or
                        any(not isinstance(e, dict) for e in c.get("events", [])) for c in chats)):
                raise ValueError
            self.chats = chats
            self.active = data.get("active", "")
            self._committed = raw
        except (AttributeError, KeyError, ValueError, TypeError, RecursionError):
            from uuid import uuid4
            backup = self.path.with_name(f"chat_history.corrupt-{uuid4().hex[:12]}.json")
            atomic_write(backup, raw)
            self.recovery_notice = f"Повреждённая история сохранена для восстановления: {backup}"
        if self.chats and not any(chat["id"] == self.active for chat in self.chats):
            self.active = self.chats[0]["id"]
        if not self.chats:
            self.new_chat()

    def save(self) -> None:
        try:
            self._committed = write_json(self.path, {"active": self.active, "chats": self.chats})
        except SettingsError:
            if self._committed is not None:
                data = json.loads(self._committed)
                self.active, self.chats = data.get("active", ""), data["chats"]
            raise

    def new_chat(self) -> dict[str, Any]:
        import uuid
        chat = {
            "id": uuid.uuid4().hex,
            "title": "Новый диалог",
            "created": datetime.now().isoformat(timespec="seconds"),
            "events": [],
        }
        self.chats.insert(0, chat)
        self.active = chat["id"]
        self.save()
        return chat

    def current(self) -> dict[str, Any]:
        for chat in self.chats:
            if chat.get("id") == self.active:
                return chat
        return self.new_chat()

    def add(self, role: str, text: str) -> None:
        import uuid
        chat = self.current()
        chat.setdefault("events", []).append({
            "id": uuid.uuid4().hex,
            "type": "line",
            "text": f"{role}: {text}",
            "context_before": [],
        })
        if chat.get("title") in ("", "Новый диалог"):
            chat["title"] = text[:48]
        self.save()

    def clear_current(self) -> None:
        chat = self.current()
        chat["events"] = []
        chat["title"] = "Новый диалог"
        self.save()


class AIClient:
    """OpenAI-compatible / Ollama client. Returns None when unavailable."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.last_error = ""

    def provider_ready(self) -> bool:
        provider = str(self.settings.get("ai_provider", "codex")).lower()
        if provider == "free_llm":
            try:
                return bool(free_llm.load_key(self.settings))
            except free_llm.RouterError:
                return False
        if provider == "ollama":
            return True
        if provider == "codex":
            return bool(self.settings.get("codex_connected", False)) and codex_install.available()
        key = self.settings.get(f"{provider}_api_key", "") or ""
        return bool(key)

    def chat(self, messages: list[dict[str, str]], cancelled=None) -> str | None:
        provider = str(self.settings.get("ai_provider", "codex")).lower()
        self.last_error = ""
        if provider == "free_llm":
            try:
                return free_llm.chat(self.settings.get("ai_base_url_free_llm", ""),
                                     free_llm.load_key(self.settings),
                                     str(self.settings.get("ai_model_free_llm", "auto") or "auto"), messages)
            except free_llm.RouterError as exc:
                self.last_error = str(exc)
                return None
        if provider == "ollama":
            return self._ollama(messages)
        if provider == "codex":
            return self._codex(messages, cancelled)
        if provider == "anthropic":
            return self._anthropic(messages)
        return self._openai_compatible(provider, messages)

    def _codex(self, messages: list[dict[str, str]], cancelled=None) -> str | None:
        names = {"user": "Пользователь", "assistant": "JARVIS"}
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        turns = "\n\n".join(f"{names[m['role']]}: {m['content']}" for m in messages if m.get("role") in names)
        prompt = (system + "\n\nТы отвечаешь в чате JARVIS. Не запускай команды и не меняй файлы.\n\n"
                  "Диалог:\n\n" + turns + "\n\nОтветь на последнее сообщение пользователя.")
        search_enabled = bool(self.settings.get("ai_web_search_enabled", False))
        if search_enabled:
            prompt += ("\nДля актуальных сведений и запросов на поиск используй веб-поиск Codex. "
                       "Приводи прямые ссылки на источники, которыми воспользовался.")
        try:
            return codex_install.chat(
                prompt, str(self.settings.get("ai_model_codex", "") or ""), cancelled=cancelled,
                web_search=search_enabled, effort=str(self.settings.get("codex_effort", "auto") or "auto"),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.last_error = str(exc) if isinstance(exc, OSError) else "Codex не ответил вовремя. Проверьте соединение и повторите."
            return None

    def _anthropic(self, messages: list[dict[str, str]]) -> str | None:
        key = str(self.settings.get("anthropic_api_key", "") or "")
        base = str(self.settings.get("ai_base_url_anthropic", "") or "https://api.anthropic.com/v1").rstrip("/")
        model = str(self.settings.get("ai_model_anthropic", "") or self.settings.get("ai_model", ""))
        if not key or not model:
            return None
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        turns = [{"role": m["role"], "content": m["content"]} for m in messages
                 if m.get("role") in ("user", "assistant")]
        try:
            r = requests.post(base + "/messages", headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                              json={"model": model, "max_tokens": 2048, "system": system, "messages": turns}, timeout=90)
            r.raise_for_status()
            return "\n".join(x.get("text", "") for x in r.json().get("content", []) if x.get("type") == "text").strip() or None
        except Exception:
            return None

    def _ollama(self, messages: list[dict[str, str]]) -> str | None:
        base = str(self.settings.get("ollama_url", "http://127.0.0.1:11434")).rstrip("/")
        model = self.settings.get("ai_model_ollama_local", "qwen3:1.7b")
        try:
            r = requests.post(f"{base}/api/chat", json={
                "model": model, "messages": messages, "stream": False,
            }, timeout=90)
            r.raise_for_status()
            return r.json().get("message", {}).get("content")
        except Exception:
            return None

    def _openai_compatible(self, provider: str, messages: list[dict[str, str]]) -> str | None:
        defaults = {
            "openai": ("https://api.openai.com/v1", "ai_model_openai"),
            "deepseek": ("https://api.deepseek.com/v1", "ai_model_deepseek"),
            "groq": ("https://api.groq.com/openai/v1", "ai_model_groq"),
            "openrouter": ("https://openrouter.ai/api/v1", "ai_model_openrouter"),
            "mistral": ("https://api.mistral.ai/v1", "ai_model_mistral"),
            "cerebras": ("https://api.cerebras.ai/v1", "ai_model_cerebras"),
            "zai": ("https://api.z.ai/api/paas/v4", "ai_model_zai"),
            "anthropic": ("https://api.anthropic.com/v1", "ai_model_anthropic"),
            "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "ai_model_gemini"),
            "huggingface": ("https://api-inference.huggingface.co/v1", "ai_model_huggingface"),
            "apinet": ("https://api.apinet.cloud/v1", "ai_model_apinet"),
            "custom": ("", "ai_model_custom"),
        }
        base_default, model_key = defaults.get(provider, ("", "ai_model"))
        base = str(self.settings.get(f"ai_base_url_{provider}", "") or base_default).rstrip("/")
        key = str(self.settings.get(f"{provider}_api_key", "") or "")
        model = str(self.settings.get(model_key, "") or self.settings.get("ai_model", ""))
        if not base or not key:
            return None
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = {"model": model, "messages": messages, "temperature": 0.7}
        try:
            r = requests.post(f"{base}/chat/completions", json=payload, headers=headers, timeout=90)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception:
            return None


def system_prompt(settings: Settings) -> str:
    personality = settings.get("system_prompt") or settings.get("ai_personality_prompt") or (
        "Ты — голосовой ассистент JARVIS для Windows. Отвечай по-русски кратко, точно, "
        "с лёгкой иронией. Помогаешь с системой, программами, поиском и повседневными задачами."
    )
    extra = []
    for key, label in (("profile_first_name", "Имя пользователя"),
                       ("profile_last_name", "Фамилия пользователя"),
                       ("profile_address", "Обращение к пользователю"),
                       ("profile_about", "Информация пользователя о себе")):
        value = str(settings.get(key, "") or "").strip()
        if value:
            extra.append(f"{label}: {value[:4000]}")
    return str(personality) + ("\n\n" + "\n".join(extra) if extra else "")
