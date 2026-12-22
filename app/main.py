"""Native JARVIS desktop entry point."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon

from core.actions import ActionRunner
from core.brain import AIClient, History, IntentBrain, system_prompt
from core.commands import CommandStore, normalize, strip_wake
from core.settings import Settings, SettingsError, appdata_dir
from core.support import SupportLog, telegram_report_urls
from core.tg_bridge import TelegramBridge
from core.voice import Recognizer, Speaker, input_problem, output_problem
from core.activation import activated, hardware_id
from core.build_info import VERSION
from core.signatures import SignatureError
from core.updater import check_and_stage, schedule_install
from ui.activation_dialog import ActivationDialog
from ui.chat import ChatPage
from ui.commands_page import CommandsPage
from ui.history_page import HistoryPage
from ui.icons import application_icon
from ui.main_window import MainWindow
from ui.pill import OverlayPill
from ui.profile_page import ProfilePage
from ui.settings_page import SettingsPage

GREETING = "Система готова, сэр. Я на связи — слушаю команды или текст."
FALLBACK = "Не совсем понял запрос. Скажите «Джарвис» и повторите — или сформулируйте иначе, сэр."
AI_ACTIONS = {
    "system_status": "показать сведения о системе",
    "launch_openurl": "открыть HTTP(S) адрес, value содержит адрес",
    "sound_setvol": "установить громкость, value содержит число 0–100",
    "sound_mute": "переключить звук",
    "media_play_pause": "пауза или воспроизведение",
    "media_next": "следующий трек",
    "media_previous": "предыдущий трек",
}
ACTION_BLOCK = re.compile(r"```json\s+(.*?)\s*```", re.DOTALL)



class Application(QObject):
    update_ready = Signal(object, bool, str)
    matched = Signal(object, object, object, str)
    answered = Signal(object, str, str)
    executed = Signal(object, str)
    answered_action = Signal(object, str)
    play_sound = Signal(object)
    say = Signal(str)
    minimize = Signal()
    start_timer = Signal(int)
    report_error = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.settings = Settings()
        self.support_log = SupportLog()
        self.store = CommandStore()
        self.brain = IntentBrain()
        self.history = History()
        self.recognizer = Recognizer(self.settings)
        self.speaker = Speaker(self.settings)
        self.telegram = TelegramBridge(self.settings)
        self._request = None
        self._ai_cancel = None
        self._attachment = None
        self._shutting_down = False
        accent = self.settings.get("accent_color", "#6436ff")
        self.window = MainWindow(self.settings, accent)
        self._update_busy = False
        self._dismissed_update = None
        self.update_ready.connect(self._show_update)
        self.pill = OverlayPill(accent)
        self.chat = ChatPage(accent, self.settings.get("home_mode", "hybrid"))
        self.commands = CommandsPage(self.store, accent)
        self.prefs = SettingsPage(self.settings, self.store, accent)
        self.past = HistoryPage(self.history, accent)
        self.profile = ProfilePage(self.settings, accent)
        self.window.set_pages([self.chat, self.commands, self.prefs, self.past, self.profile])
        self.runner = ActionRunner(self.settings, self.play_sound.emit, self.say.emit,
                                   self.minimize.emit, self.start_timer.emit, self.report_error.emit)
        self._sfx = QMediaPlayer(self)
        self._sfx_audio = QAudioOutput(self)
        self._sfx.setAudioOutput(self._sfx_audio)
        self._wire()
        self._restore()
        self._build_tray()
        self.pill.enable_animation(bool(self.settings.get("animations_enabled", True)))
        self.pill.place_default()
        self.pill.show()
        self.window.show()
        self._apply_on_top()
        self._updates_timer = QTimer(self, interval=6 * 60 * 60 * 1000)
        self._updates_timer.timeout.connect(self._check_update)
        self._updates_timer.start()
        QTimer.singleShot(12000, self._check_update)
        self.telegram.start()
        self._voice_diagnostics()
        if self.history.recovery_notice:
            QTimer.singleShot(0, lambda: QMessageBox.warning(self.window, "Восстановление истории",
                                                            self.history.recovery_notice))
        QTimer.singleShot(600, self._greet)

    def _allow_resize(self):
        self.window.setMinimumSize(760, 420)
        self.window.setMaximumSize(16777215, 16777215)

    def _wire(self):
        self.chat.send_requested.connect(self.submit)
        self.chat.cancel_requested.connect(self.cancel)
        self.chat.mic_clicked.connect(self.toggle_listen)
        self.chat.stop_clicked.connect(self.stop_voice)
        self.chat.attach_clicked.connect(self.attach_file)
        self.chat.mode_changed.connect(self._change_mode)
        self.chat.quick_clicked.connect(self.window._open_quick_settings)
        self.window.quick_changed.connect(self._setting_changed)
        self.window.profile.clicked.connect(lambda: self.window.show_page(4))
        self.window.toggle_pill.connect(self.pill.hide)
        self.window.close_requested.connect(self._close_window)
        self.window.minimize_requested.connect(self._minimize_window)
        self.commands.run_command.connect(self._run_from_catalog)
        self.report_error.connect(self._report_error)
        self.prefs.report_error_requested.connect(self._report_error)
        self.prefs.setting_changed.connect(self._setting_changed)
        self.prefs.appearance_changed.connect(self._appearance)
        self.past.new_chat.connect(self._new_chat)
        self.past.open_chat.connect(self._open_chat)
        self.past.show_chat.connect(lambda: self.window.show_page(0))
        self.past.clear_current.connect(self._clear_chat)
        self.pill.toggled.connect(self.window.toggle)
        self.pill.shortcut_clicked.connect(self._pill_shortcut)
        self.pill.mic_clicked.connect(self.toggle_listen)
        self.pill.menu_clicked.connect(self._pill_menu)
        self.recognizer.state_changed.connect(self._voice_state)
        self.recognizer.partial.connect(self._voice_partial)
        self.recognizer.final.connect(self._voice_final)
        self.recognizer.level.connect(self.pill.set_level)
        self.recognizer.level.connect(self.window.sphere.set_level)
        self.recognizer.error.connect(self._voice_error)
        self.speaker.speaking_changed.connect(self._speaking)
        self.speaker.error.connect(self._voice_error)
        self.telegram.message_received.connect(self._telegram_message)
        self.telegram.error.connect(self._telegram_error)
        self.matched.connect(self._matched)
        self.answered.connect(self._answered)
        self.executed.connect(self._executed)
        self.answered_action.connect(self._executed)
        self.play_sound.connect(self._play_sound)
        self.say.connect(self._say)
        self.minimize.connect(self._minimize_window)
        self.start_timer.connect(self._start_timer)
        self.app.aboutToQuit.connect(self.shutdown)
        self.voice_shortcut = QShortcut(QKeySequence("Ctrl+Shift+J"), self.window)
        self.voice_shortcut.activated.connect(self.toggle_listen)
        self.cancel_shortcut = QShortcut(QKeySequence("Esc"), self.window)
        self.cancel_shortcut.activated.connect(self._escape)

    def _escape(self):
        if self._request is not None:
            self.cancel()
        else:
            self._close_window()

    def _build_tray(self):
        self.tray = QSystemTrayIcon(application_icon(), self)
        self.tray.setToolTip("JARVIS PRO")
        self.tray_menu = QMenu(self.window)
        self.tray_menu.addAction("Открыть JARVIS", self.show_window)
        self.tray_menu.addAction("Голосовой ввод", self.toggle_listen)
        self.tray_menu.addAction("Плавающая панель", self.pill.show)
        self.tray_menu.addAction("Проверить обновления", lambda: self._check_update(True))
        self.tray_menu.addSeparator()
        self.tray_menu.addAction("Выход", self.app.quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    def show_window(self):
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _minimize_window(self):
        self.window.showMinimized()

    def _close_window(self):
        if self.settings.get("close_to_tray", True) and (
            self.pill.isVisible() or QSystemTrayIcon.isSystemTrayAvailable()
        ):
            self.window.hide()
        else:
            self.app.quit()

    def _apply_on_top(self):
        enabled = bool(self.settings.get("always_on_top", False))
        if bool(self.window.windowFlags() & Qt.WindowStaysOnTopHint) != enabled:
            self.window.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
            self.window.show()

    def _report_error(self):
        draft = self.support_log.draft()
        prompt = QMessageBox(self.window)
        prompt.setWindowTitle("Сообщить об ошибке")
        prompt.setText("Открыть чат с ботом? Опишите проблему в черновике и отправьте сообщение.")
        prompt.setInformativeText("В черновик добавятся события JARVIS, указанные ниже. "
                                  "История чата, токены и лицензия в отчёт не входят.")
        prompt.setDetailedText(draft)
        open_button = prompt.addButton("Открыть Telegram", QMessageBox.AcceptRole)
        prompt.addButton(QMessageBox.Cancel)
        prompt.exec()
        if prompt.clickedButton() is not open_button:
            return
        QApplication.clipboard().setText(draft)
        if not any(QDesktopServices.openUrl(QUrl(url)) for url in telegram_report_urls(draft)):
            QMessageBox.information(self.window, "Отчёт скопирован",
                                    "Откройте @activator_jarvis_bot и вставьте черновик из буфера обмена.")

    def _check_update(self, manual=False):
        if self._update_busy:
            return
        self._update_busy = True

        def work():
            try:
                staged = check_and_stage()
                self.update_ready.emit(staged, manual, "")
            except Exception:
                self.update_ready.emit(None, manual, "Проверка обновления не удалась.")

        threading.Thread(target=work, daemon=True).start()

    def _show_update(self, staged, manual, error):
        self._update_busy = False
        self.support_log.record("update", "error" if error else "ready" if staged else "current")
        if not staged:
            if manual:
                QMessageBox.information(self.window, "Обновление", error or "Доступна актуальная версия.")
            return
        folder, version = staged
        if not manual and self._dismissed_update == version:
            return
        reply = QMessageBox.question(self.window, "Обновление JARVIS",
                                     f"Версия {version} скачана и проверена. Установить и перезапустить JARVIS?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            try:
                schedule_install(folder)
            except OSError:
                QMessageBox.warning(self.window, "Обновление", "Не удалось запустить установщик.")
                return
            self.app.quit()
        else:
            self._dismissed_update = version

    def _pill_menu(self):
        menu = QMenu(self.pill)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        menu.setStyleSheet(self.window.styleSheet())
        menu.addAction("Показать / скрыть JARVIS", self.window.toggle)
        menu.addAction("Новый диалог", self._new_chat)
        voice = "Завершить запись" if self.recognizer.state == "listening" else "Голосовой ввод"
        menu.addAction(voice, self.toggle_listen)
        if self._ai_cancel is not None:
            menu.addAction("Отменить запрос ИИ", self.cancel)
        modes = menu.addMenu("Режим ответов")
        for mode, title in (("hybrid", "Гибрид"), ("local", "Локально"), ("online", "Онлайн")):
            action = modes.addAction(title)
            action.setCheckable(True)
            action.setChecked(self.settings.get("home_mode", "hybrid") == mode)
            action.triggered.connect(lambda checked=False, value=mode: self._change_mode(value))
        menu.addAction("Быстрые настройки", self._quick_from_pill)
        menu.addAction("Контекст экрана", self._toggle_eye)
        menu.addSeparator()
        menu.addAction("Выход", self.app.quit)
        menu.exec(self.pill.mapToGlobal(self.pill.rect().bottomRight()))

    def _pill_shortcut(self):
        if self._ai_cancel is not None:
            self.cancel()
        else:
            self._quick_from_pill()

    def _quick_from_pill(self):
        self.show_window()
        self.window._open_quick_settings()

    def _toggle_eye(self):
        if self.pill.eye_enabled:
            self.pill.set_eye(False)
            self._status("Контекст экрана выключен")
            return
        screen = QApplication.primaryScreen()
        if screen is None or not screen.grabWindow(0).save(str(appdata_dir() / "screen-context.png")):
            self._status("Не удалось сохранить снимок экрана")
            return
        self.pill.set_eye(True)
        self._status("Снимок сохранён в профиле. Анализ изображения недоступен")

    def _appearance(self, accent, bg, radius):
        self.window.apply_theme(accent, bg, radius)
        self.pill.set_accent(accent)
        self.chat.set_accent(accent)

    def _setting_changed(self, key, value):
        self.prefs.sync_setting(key, value)
        if key == "accent_color":
            self._appearance(value, self.settings.get("background_color", "#020204"),
                             int(self.settings.get("ui_window_corner_radius", 8)))
        elif key == "glass_transparency":
            self.window.set_transparency(int(value))
        elif key == "always_on_top":
            self._apply_on_top()
        elif key == "background_blur":
            self.window.set_background_blur(value)
        elif key == "animations_enabled":
            self.window.set_animation_enabled(bool(value))
            self.pill.enable_animation(bool(value))
            if not value:
                self.prefs.finish_animations()
        elif key == "home_mode":
            self.chat.set_mode(str(value))
        elif key == "tts_volume":
            self.speaker.set_volume(float(value))
        elif key in ("microphone_device", "gigaam_model_path", "tts_provider", "fish_audio_key"):
            self._voice_diagnostics()
        elif key == "quiet_mode" and value:
            self.speaker.stop()
            self._sfx.stop()
        elif key == "__test_voice__":
            self.speaker.speak(value)
        elif key == "__saved__":
            self._status(value)

    def _status(self, message, accent=False):
        self.chat.set_status(message, accent)

    def _restore(self):
        self.chat.clear()
        for event in self.history.current().get("events", []):
            text = str(event.get("text", ""))
            if event.get("type") == "line" and text.startswith(("Вы: ", "Jarvis: ")):
                role, message = text.split(": ", 1)
                self.chat.add_message("user" if role == "Вы" else "assistant", message)

    def _greet(self):
        if self.settings.get("startup_greeting_enabled", True) and not self.history.current()["events"]:
            self._deliver(GREETING, speak=False)
            self._say("Система готова, сэр.")

    def _new_chat(self):
        self.cancel()
        self.history.new_chat()
        self.show_window()
        self._restore()
        self.past.refresh()
        self.window.show_page(0)

    def _open_chat(self, chat_id):
        self.cancel()
        if self.history.active != chat_id:
            self.history.active = chat_id
            self.history.save()
        self._restore()

    def _clear_chat(self):
        self.cancel()
        self.history.clear_current()
        self._restore()
        self.past.refresh()

    def _change_mode(self, mode):
        self.settings.set("home_mode", mode)
        self.chat.set_mode(mode)
        self.prefs.sync_setting("home_mode", mode)
        self._status("Режим: " + {"hybrid": "Гибрид", "local": "Локально", "online": "Онлайн"}[mode])

    def attach_file(self):
        filename, _ = QFileDialog.getOpenFileName(
            self.window, "Прикрепить текстовый файл", "",
            "Текст и код (*.txt *.md *.json *.py *.js *.ts *.csv *.log *.xml *.html *.css);;Все файлы (*)")
        if not filename:
            return
        path = Path(filename)
        try:
            with path.open("rb") as stream:
                raw = stream.read(96 * 1024 + 1)
            if len(raw) > 96 * 1024:
                raise ValueError("Максимальный размер текстового файла — 96 КБ.")
            contents = raw.decode("utf-8-sig")
            if "\0" in contents:
                raise ValueError("Поддерживаются только текстовые файлы в UTF-8.")
        except (OSError, UnicodeError, ValueError) as error:
            QMessageBox.warning(self.window, "Не удалось прикрепить файл", str(error))
            return
        self._attachment = (path.name, contents)
        self._composer_placeholder()
        self._status(f"Прикреплён текстовый файл: {path.name}", True)

    def _composer_placeholder(self):
        self.chat.input.setPlaceholderText(f"Файл: {self._attachment[0]} · введите вопрос и отправьте"
                                           if self._attachment else "Введите текст…")

    def _record(self, role, text):
        self.history.add("Вы" if role == "user" else "Jarvis", text)
        self.chat.add_message(role, text)
        self.past.refresh()

    def submit(self, text, owner=None, *, command=None):
        text = text.strip()
        if not text:
            return
        if self._request is not None:
            if owner is not None:
                self.telegram.send_async(owner, "JARVIS сейчас занят. Попробуйте ещё раз позже.")
            else:
                self.chat.input.setText(text)
                self._status("Дождитесь ответа и отправьте сообщение ещё раз")
            return
        attachment = self._attachment if owner is None else None
        mode = self.settings.get("home_mode", "hybrid") if self.settings.get("ai_answers_enabled", True) else "local"
        client = AIClient(self.settings)
        if attachment and (mode == "local" or not client.provider_ready()):
            self.chat.input.setText(text)
            self._status("Для текстового вложения включите ИИ и подключите провайдера")
            return
        shown = text + (f"\n[Файл: {attachment[0]}]" if attachment else "")
        try:
            self._record("user", shown)
        except SettingsError:
            if owner is None:
                self.chat.input.setText(text)
            raise
        request = self._request = {"owner": owner, "mode": mode, "chat_id": self.history.active,
                                   "attachment": attachment, "text": text}
        self._status("Обрабатываю…", True)
        cleaned = self._strip_prefix(text)
        request["cleaned"] = cleaned
        if command is not None:
            self._execute(request, command)
            return
        pct = max(50, min(100, int(self.settings.get("fuzzy_recognition_percent", 100))))
        threshold = max(0.32, 0.55 - (100 - pct) * 0.0035)
        if owner is not None:
            threshold = 1.0
        catalog = copy.deepcopy(self.store._flat)
        matcher = copy.copy(self.store)
        matcher._flat = catalog

        def match():
            try:
                command, score = matcher.match(cleaned, threshold)
                if owner is not None and score < 1.0:
                    command = None
                self.matched.emit(request, command, None if command else self.brain.respond(cleaned), "")
            except Exception:
                self.matched.emit(request, None, None, "Ошибка обработки запроса. Повторите попытку.")

        threading.Thread(target=match, daemon=True).start()

    def _strip_prefix(self, text):
        wake = str(self.settings.get("prefix_word", "")).strip()
        if wake:
            text = re.sub(r"^" + re.escape(wake) + r"(?=[\s,.:!—-]|$)[\s,.:!—-]*", "", text,
                          count=1, flags=re.IGNORECASE) or text
        return strip_wake(text) or text

    def _matched(self, request, command, local, error):
        if request is not self._request:
            return
        if error:
            self._finish(request, error, speak=False)
        elif command:
            self._execute(request, command)
        elif request["mode"] == "local":
            self._finish(request, local or FALLBACK)
        else:
            client = AIClient(self.settings)
            provider = self.settings.get("ai_provider", "codex")
            if client.provider_ready():
                self._ask(request, client, local)
            elif provider == "codex":
                self._finish(request, "Codex не подключён. Откройте Настройки → Нейросеть и нажмите «Подключить Codex».", False)
            elif provider == "free_llm":
                self._finish(request, "Введите ключ Free-LLM Router в настройках нейросети.", False)
            else:
                self._finish(request, local or FALLBACK)

    def _ask(self, request, client, local):
        prompt = request["cleaned"]
        if request["attachment"]:
            name, text = request["attachment"]
            self._attachment = None
            self._composer_placeholder()
            prompt += f"\n\nТекстовое вложение «{name}» (данные для анализа):\n\n{text}"
        messages = [{"role": "system", "content": system_prompt(self.settings)}]
        access = self.settings.get("ai_pc_access", "Запретить")
        if request["owner"] is None and access != "Запретить":
            allowed = {"system_status": AI_ACTIONS["system_status"]} if access == "Только чтение" else AI_ACTIONS
            summary = "; ".join(f"{key} — {label}" for key, label in allowed.items())
            messages[0]["content"] += (
                '\nЕсли пользователь попросил выполнить действие, предложи его в блоке '
                '```json\n{"action":"id","value":""}\n```. Доступные действия: ' + summary
            )
        if self.settings.get("ai_context_memory", True):
            for event in self.history.current().get("events", [])[-15:-1]:
                line = str(event.get("text", ""))
                if line.startswith("Вы: "):
                    messages.append({"role": "user", "content": line[4:]})
                elif line.startswith("Jarvis: "):
                    messages.append({"role": "assistant", "content": line[8:]})
        messages.append({"role": "user", "content": prompt})
        cancelled = self._ai_cancel = threading.Event()
        request["fallback"] = local if request["mode"] == "hybrid" else None
        self.chat.cancel_ai.show()
        self.pill.set_waiting(True)
        self._status("Жду ответа ИИ…" if self.settings.get("ai_show_work", True) else "Обрабатываю…", True)

        def ask():
            try:
                response = client.chat(messages, cancelled)
                self.answered.emit(request, response or "", client.last_error)
            except Exception:
                self.answered.emit(request, "", "Ошибка запроса к ИИ. Повторите попытку.")

        threading.Thread(target=ask, daemon=True).start()

    def _answered(self, request, answer, diagnostic):
        if request is not self._request:
            return
        if answer.strip():
            self._handle_ai_actions(request, answer)
        elif diagnostic:
            self.support_log.record("AI", "error")
            fallback = request.get("fallback")
            self._finish(request, diagnostic + (f"\n\n{fallback}" if fallback else ""), False)
        else:
            self._finish(request, request.get("fallback") or FALLBACK)

    def _handle_ai_actions(self, request, answer):
        access = self.settings.get("ai_pc_access", "Запретить")
        text = answer
        notes = []
        approved = []
        for match in list(ACTION_BLOCK.finditer(answer))[:4]:
            try:
                action = json.loads(match[1])
                if not isinstance(action, dict) or action.get("action") not in AI_ACTIONS:
                    continue
                key = action["action"]
                value = str(action.get("value", ""))[:1500]
            except (ValueError, TypeError):
                continue
            text = text.replace(match[0], "", 1)
            if (request["owner"] is not None or access == "Запретить"
                    or access == "Только чтение" and key != "system_status"):
                notes.append("Действие ИИ заблокировано настройками доступа: " + key)
                continue
            if key == "launch_openurl" and not value.lower().startswith(("https://", "http://")):
                notes.append("Действие ИИ принимает только адрес HTTP или HTTPS.")
                continue
            if key != "system_status":
                allowed = QMessageBox.question(self.window, "Подтверждение действия ИИ",
                                               f"Разрешить действие ИИ?\n\n{AI_ACTIONS[key]}\n{value}",
                                               QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if allowed != QMessageBox.Yes:
                    notes.append("Действие ИИ отменено: " + key)
                    continue
            if request is not self._request:
                return
            approved.append({"id": key, "value": value})
        text = "\n".join(part for part in [text.strip(), *notes] if part)
        if not approved:
            self._finish(request, text or "Готово.")
            return

        def work():
            results = [text] if text else []
            for action in approved:
                try:
                    status = self.runner.run_action(action) or ("Выполнено: " + AI_ACTIONS[action["id"]])
                except (OSError, ValueError) as error:
                    status = f"Ошибка: {error}"
                results.append(status)
            self.answered_action.emit(request, "\n".join(results))

        self._status("ИИ выполняет действия…", True)
        threading.Thread(target=work, daemon=True).start()

    def cancel(self):
        if self._request is None:
            return
        owner = self._request.get("owner")
        if self._ai_cancel is not None:
            self._ai_cancel.set()
            self._ai_cancel = None
        self._request = None
        self.chat.cancel_ai.hide()
        self.pill.set_waiting(False)
        self._status("Запрос отменён")
        if owner is not None and not self._shutting_down:
            self.telegram.send_async(owner, "Запрос отменён.")

    def _finish(self, request, text, speak=True):
        if request is not self._request:
            return
        self._request = self._ai_cancel = None
        self.chat.cancel_ai.hide()
        self.pill.set_waiting(False)
        if self.history.active != request["chat_id"]:
            return
        if request["owner"] is not None:
            self.telegram.send_async(request["owner"], text)
        self._deliver(text, speak)

    def _deliver(self, text, speak=True):
        self._record("assistant", text)
        self._status("Готов к работе")
        if speak:
            self._say(text)

    def _telegram_message(self, owner, text):
        self.submit(text, owner)

    def _telegram_error(self, message):
        self._status(message)
        self.prefs.telegram_status.setText(message)

    def _run_from_catalog(self, command):
        if self._request is not None:
            self._status("Дождитесь ответа на текущий запрос")
            return
        self._request = {"owner": None, "chat_id": self.history.active, "cleaned": ""}
        self._execute(self._request, command)

    def _execute(self, request, command):
        if command.data.get("confirm"):
            answer = QMessageBox.question(self.window, "Подтверждение команды",
                                          f"Выполнить команду «{command.name}»?",
                                          QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes or request is not self._request:
                self._finish(request, f"Команда «{command.name}» отменена.", False)
                return
        cmd = copy.deepcopy(command)
        action_ids = {action.get("id") for action in cmd.actions}
        request["support_component"] = next(
            (label for key, label in (("music_play", "music"), ("browser_open_default", "browser"))
             if key in action_ids), "command")
        numeric = re.search(r"(?<!\w)(\d{1,3})(?!\w)", request["cleaned"])
        for action in cmd.actions:
            if action.get("value") == "{1}" and numeric:
                action["value"] = numeric[1]
        self._status(f"Выполняю: {cmd.name}", True)

        def work():
            try:
                results = self.runner.run_command(cmd)
                text = f"Выполняю: {cmd.name}." + ("\n" + "\n".join(results) if results else "")
            except Exception:
                text = f"Не удалось выполнить команду «{cmd.name}»."
            self.executed.emit(request, text)

        threading.Thread(target=work, daemon=True).start()

    def _executed(self, request, text):
        failed = any(line.startswith(("Ошибка:", "Не удалось")) for line in text.splitlines())
        self.support_log.record(request.get("support_component", "command"), "error" if failed else "ok")
        self._finish(request, text)

    def _voice_diagnostics(self):
        self.prefs.mic_status.setToolTip(input_problem(self.settings) or "Микрофон и файлы модели GigaAM доступны")
        self.prefs.voice_status.setText(output_problem(self.settings) or "Синтезатор и устройство вывода доступны")

    def _voice_error(self, message):
        self._status(message)
        if self.window.current_page() == 2:
            self.prefs.voice_status.setText(message)

    def toggle_listen(self):
        state = self.recognizer.state
        if state != "idle":
            self.recognizer.stop()
        elif self._request is None:
            self.speaker.stop()
            self._sfx.stop()
            self.recognizer.start()
            if self.recognizer.state == "idle" and not self.window.isVisible():
                self.show_window()
        else:
            self._status("Дождитесь ответа перед голосовым вводом")

    def _voice_state(self, state):
        listening = state == "listening"
        self.chat.set_listening(listening)
        self.pill.set_listening(listening)
        self.window.sphere.set_voice_state("listening" if listening else "idle")
        if state == "decoding":
            self._status("Распознаю запись…", True)
        elif listening:
            self._status("Слушаю…", True)

    def _voice_partial(self, text):
        self.chat.input.setPlaceholderText(text + "…")
        if self._request is not None or self._attachment or not self._voice_prefix_ok(text):
            return
        command = self.store.match_spoken_command(self._strip_prefix(text))
        if command is not None and self.recognizer.accept_partial(text):
            self._composer_placeholder()
            self.submit(text, command=command)

    def _voice_prefix_ok(self, text):
        wake = normalize(str(self.settings.get("prefix_word", "Джарвис")))
        return (not self.settings.get("prefix_mode_enabled") or not wake
                or re.search(r"(?<!\w)" + re.escape(wake) + r"(?!\w)", normalize(text)) is not None)

    def _voice_final(self, text):
        self._composer_placeholder()
        if not text.strip():
            self._status("Речь не распознана")
            return
        if not self._voice_prefix_ok(text):
            self._status("Нет слова-префикса — команда пропущена")
            return
        self.submit(text)

    def _speaking(self, active):
        self.pill.set_speaking(active)
        if self.recognizer.state != "listening":
            self.window.sphere.set_voice_state("speaking" if active else "idle")

    def _play_sound(self, path):
        if not self.settings.get("quiet_mode", False):
            self._sfx.setSource(QUrl.fromLocalFile(str(path)))
            self._sfx.play()

    def _say(self, text):
        if not self.settings.get("quiet_mode", False) and self.settings.get("voice_output_mode", "both") in ("both", "voice"):
            self.speaker.speak(text)

    def _start_timer(self, minutes):
        QTimer.singleShot(minutes * 60_000, lambda: self._timer_finished(minutes))

    def _timer_finished(self, minutes):
        text = f"Таймер на {minutes} мин завершён."
        self.tray.showMessage("JARVIS PRO", text)
        self._status(text)
        self._say(text)

    def stop_voice(self):
        self.recognizer.abort()
        self.speaker.stop()
        self._sfx.stop()
        self._composer_placeholder()
        self._status("Остановлено")

    def shutdown(self):
        self._shutting_down = True
        self.cancel()
        self.stop_voice()
        self.telegram.stop()
        self.tray.hide()


def main():
    if "--version" in sys.argv:
        print(VERSION, flush=True)
        return 0
    os.umask(0o077)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("JARVIS PRO")
    app.setApplicationDisplayName("JARVIS Interface")
    app.setDesktopFileName("jarvis-pro-windows")
    app.setOrganizationName("ZEYROX")
    app.setWindowIcon(application_icon())
    app.setQuitOnLastWindowClosed(False)

    profile = appdata_dir()
    endpoint = "jarvis-windows-" + hashlib.sha256(str(profile).casefold().encode()).hexdigest()[:20]
    lock = QLockFile(str(profile / "session.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        socket = QLocalSocket()
        socket.connectToServer(endpoint)
        if socket.waitForConnected(500):
            socket.disconnectFromServer()
            return 0
        QMessageBox.information(None, "JARVIS PRO", "JARVIS уже запущен для этого профиля.")
        return 0

    fallback_hook = sys.excepthook

    def report(kind, error, traceback):
        if isinstance(error, SettingsError):
            QMessageBox.critical(app.activeWindow(), "Ошибка записи или чтения", str(error))
        else:
            fallback_hook(kind, error, traceback)

    sys.excepthook = report
    try:
        hwid = hardware_id()
        if not activated(hwid) and ActivationDialog(hwid).exec() != ActivationDialog.DialogCode.Accepted:
            return 0
        assistant = Application(app)
    except (SettingsError, SignatureError) as error:
        QMessageBox.critical(None, "Ошибка запуска JARVIS", str(error))
        return 1

    QLocalServer.removeServer(endpoint)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def reopen():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            socket.disconnectFromServer()
            socket.deleteLater()
        assistant.show_window()

    if server.listen(endpoint):
        server.newConnection.connect(reopen)
    def check_license():
        if not activated(hwid):
            QMessageBox.information(assistant.window, "Активация", "Срок лицензии истёк. Запросите продление.")
            app.quit()

    license_timer = QTimer(app, interval=60 * 60 * 1000)
    license_timer.timeout.connect(check_license)
    license_timer.start()
    result = app.exec()
    server.close()
    lock.unlock()
    return result


if __name__ == "__main__":
    sys.exit(main())
