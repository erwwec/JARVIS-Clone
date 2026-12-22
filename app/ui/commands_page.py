# -*- coding: utf-8 -*-
"""Command catalog page: browse, search, toggle, edit and run commands."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, Qt, QRectF, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit,
                               QPushButton, QStyle, QTableWidget, QTreeWidget, QTreeWidgetItem, QStackedWidget, QScrollArea,
                               QVBoxLayout, QWidget)

from .icons import icon_pixmap
from .widgets import IconButton, ToggleSwitch


ACTION_IDS = [
    "sound_playstream", "keyboard_hotkey", "launch_openurl", "launch_command_line",
    "inputkeys_send", "media_next", "media_previous", "media_play_pause",
    "media_seek_seconds", "media_seek_percent", "window_minimize", "window_maximize",
    "window_normalize", "window_close", "window_switch", "window_undo", "window_redo",
    "system_lock_screen", "system_sleep", "system_monitor_off", "system_diagnostics",
    "system_status", "sound_setvol", "mouse_leftclick", "catalog_open",
    "voice_say",
]


class ActionEditor(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Действие", "Значение / параметр"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.table.setColumnWidth(0, 180)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMaximumHeight(180)
        row = QHBoxLayout()
        label = QLabel("Действия")
        row.addWidget(label)
        row.addStretch(1)
        add = QPushButton("＋ Добавить")
        add.clicked.connect(lambda: self.add_row())
        rem = QPushButton("Удалить")
        rem.clicked.connect(self.remove_selected)
        row.addWidget(add)
        row.addWidget(rem)
        layout.addLayout(row)
        self.table.setMinimumHeight(90)
        layout.addWidget(self.table, 1)

    def add_row(self, action_id: str = "keyboard_hotkey", value: str = "", original: dict | None = None) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        combo = QComboBox()
        combo.addItems(ACTION_IDS)
        if action_id not in ACTION_IDS:
            combo.addItem(action_id)
        combo.setCurrentText(action_id)
        combo._original_action = dict(original or {})
        self.table.setCellWidget(r, 0, combo)
        combo.installEventFilter(self)
        edit = QLineEdit(value)
        edit.setPlaceholderText("ctrl+shift+t / https://... / текст")
        self.table.setCellWidget(r, 1, edit)
        edit.installEventFilter(self)
        if not value:
            edit.setFocus()

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.MouseButtonPress:
            for row in range(self.table.rowCount()):
                if obj is self.table.cellWidget(row, 0) or obj is self.table.cellWidget(row, 1):
                    self.table.selectRow(row)
                    break
        return super().eventFilter(obj, event)

    def remove_selected(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not rows and self.table.currentRow() >= 0:
            rows = [self.table.currentRow()]
        for r in rows:
            self.table.removeRow(r)

    def actions(self) -> list[dict[str, Any]]:
        out = []
        for r in range(self.table.rowCount()):
            combo = self.table.cellWidget(r, 0)
            edit = self.table.cellWidget(r, 1)
            if combo and edit:
                data = dict(combo._original_action)
                selected = combo.currentText()
                if data.get("id") != selected:
                    data["name"] = selected
                data.setdefault("name", selected)
                data.setdefault("description", "")
                data.update({"id": selected, "value": edit.text()})
                out.append(data)
        return out

    def set_actions(self, actions: list[dict[str, Any]]) -> None:
        self.table.setRowCount(0)
        for a in actions:
            self.add_row(str(a.get("id", "")), str(a.get("value", "")), a)


class CommandEditor(QWidget):
    """In-page command editor; the catalogue remains visible in the sidebar."""
    saved = Signal()
    cancelled = Signal()

    def __init__(self, store, accent="#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.setStyleSheet(f"""
            QLineEdit, QPlainTextEdit, QComboBox {{ background: #303030; color: #eeeeee;
                border: 1px solid #484848; border-radius: 5px; padding: 6px 9px; }}
            QLineEdit[readOnly="true"] {{ color: #999999; }}
            QPushButton {{ background: #333333; color: #eeeeee; border: none;
                border-radius: 6px; padding: 7px 13px; }}
            QPushButton:hover {{ background: #454545; }}
            QPushButton:disabled {{ color: #777777; background: #292929; }}
            QPushButton#Accent {{ background: {accent}; color: white; }}
            QPushButton#Accent:hover {{ background: {QColor(accent).lighter(115).name()}; }}
            QTableWidget {{ background: #202020; border: none; border-radius: 6px;
                selection-background-color: #45404f; gridline-color: #333333; }}
            QTableWidget::item:selected {{ background: #45404f; }}
            QHeaderView::section {{ background: #282828; color: #bbbbbb; border: none; padding: 4px; }}
            QScrollBar:vertical {{ width: 8px; margin: 1px; background: #191919; }}
            QScrollBar::handle:vertical {{ background: #666666; border-radius: 3px; min-height: 30px; }}
        """)
        self.store = store
        self.command = None
        self._baseline = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(8)
        tabs = QHBoxLayout(); tabs.addStretch(1)
        command_tab = QPushButton("Команда"); command_tab.setObjectName("Accent")
        command_tab.setFixedWidth(130)
        bundle_tab = QPushButton("Связка"); bundle_tab.setFixedWidth(130)
        bundle_tab.setEnabled(False)
        bundle_tab.setToolTip("Связки команд пока не реализованы")
        tabs.addWidget(command_tab); tabs.addWidget(bundle_tab); tabs.addStretch(1)
        layout.addLayout(tabs)

        form = QFormLayout(); form.setHorizontalSpacing(14); form.setVerticalSpacing(7)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.name = QLineEdit(); self.name.setPlaceholderText("Новая команда")
        self.phrase = QPlainTextEdit(); self.phrase.setPlaceholderText("Например: пора за работу; начинаем")
        self.phrase.setToolTip("Несколько фраз можно разделить точкой с запятой или запятой")
        self.phrase.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.phrase.setFixedHeight(35)
        self.location = QComboBox(); self.location.setEditable(True)
        self.optional = QLineEdit(); self.optional.setReadOnly(True)
        self.optional.setPlaceholderText("Пока недоступно")
        self.optional.setToolTip("Изменение необязательных слов пока не поддерживается")
        form.addRow("Название", self.name)
        form.addRow("Фразы запуска", self.phrase)
        form.addRow("Необязательные слова", self.optional)
        form.addRow("Раздел", self.location)
        layout.addLayout(form)
        self.actions = ActionEditor()
        layout.addWidget(self.actions)

        self.enabled = ToggleSwitch(); self.confirm = ToggleSwitch()
        for label, toggle in (("Команда включена", self.enabled), ("Подтверждать запуск", self.confirm)):
            row = QHBoxLayout(); row.addWidget(QLabel(label)); row.addStretch(1); row.addWidget(toggle)
            layout.addLayout(row)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        buttons = QHBoxLayout(); buttons.addStretch(1)
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.cancelled.emit)
        save = QPushButton("Сохранить"); save.setObjectName("Accent"); save.clicked.connect(self.saved.emit)
        buttons.addWidget(cancel); buttons.addWidget(save)
        outer.addLayout(buttons)

    def open_command(self, command=None) -> None:
        self.command = command
        self.name.setText(command.name if command else "")
        self.phrase.setPlainText(command.phrase if command else "")
        self.location.clear(); self.location.addItems(self.store.location_order)
        if command: self.location.setCurrentText(command.location)
        elif self.store.location_order: self.location.setCurrentIndex(0)
        else: self.location.setCurrentText("Новые")
        self.optional.setText(str(command.data.get("optional_phrase") or "") if command else "")
        self.enabled.setChecked(command.enabled if command else True)
        self.confirm.setChecked(bool(command.data.get("confirm")) if command else False)
        self.actions.set_actions(command.actions if command else [])
        self._baseline = self.payload()

    def payload(self) -> dict[str, Any]:
        data = dict(self.command.data) if self.command else {}
        data.update({"name": self.name.text().strip() or "Без названия",
                     "phrase": self.phrase.toPlainText().strip(),
                     "enabled": self.enabled.isChecked(), "confirm": self.confirm.isChecked(),
                     "actions": self.actions.actions(), "location": self.location.currentText().strip()})
        return data

    def is_dirty(self) -> bool:
        return self._baseline is not None and self.payload() != self._baseline


class CommandRowDelegate(QAbstractItemDelegate):
    """Folder headers and rounded command cards, as in the original app."""

    def __init__(self, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.accent = QColor(accent)
        self._icon = QIcon(icon_pixmap("commands", "#c9c9d8", 16))

    def sizeHint(self, option, index) -> None:
        from PySide6.QtCore import QSize
        if not index.parent().isValid():
            return QSize(option.rect.width(), 62)
        return QSize(option.rect.width(), 46)

    def paint(self, painter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(option.rect).adjusted(4, 3, -6, -3)
        name = str(index.data(Qt.DisplayRole) or "")
        if not index.parent().isValid():
            palette = ("#293942", "#382d30", "#293b32", "#343b42", "#38352e", "#302d39")
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette[index.row() % len(palette)]))
            painter.drawRoundedRect(r, 10, 10)
            expanded = bool(option.state & QStyle.State_Open)
            painter.setPen(QPen(QColor("#b9b9c8")))
            tri_x = r.left() + 8
            if expanded:
                painter.drawLine(tri_x, r.center().y() + 2, tri_x + 5, r.center().y() - 3)
                painter.drawLine(tri_x + 5, r.center().y() - 3, tri_x + 10, r.center().y() + 2)
            else:
                painter.drawLine(tri_x + 2, r.center().y() - 4, tri_x + 7, r.center().y())
                painter.drawLine(tri_x + 7, r.center().y(), tri_x + 2, r.center().y() + 4)
            painter.setPen(QColor("#e8e8f2"))
            painter.drawText(r.adjusted(24, 0, 0, 0), Qt.AlignVCenter, name)
        else:
            selected = bool(option.state & QStyle.State_Selected)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#3a3a40") if selected else QColor("#2b2b31"))
            painter.drawRoundedRect(r, 11, 11)
            self._icon.paint(painter, QRectF(r.left() + 12, r.center().y() - 8, 16, 16).toRect())
            col = QColor("#ffffff") if selected else QColor("#d9d9e8")
            if index.data(Qt.UserRole + 1) is False:
                col = QColor("#777786")
            painter.setPen(col)
            painter.drawText(r.adjusted(42, 0, -12, 0), Qt.AlignVCenter, name)
        painter.restore()


class CommandsPage(QWidget):
    run_command = Signal(object)

    def __init__(self, store, accent: str = "#6436ff", parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self._accent = accent
        self._location: str | None = None
        self._filter = "all"
        self._commands: list = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 8, 24, 16)
        layout.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(12)
        title = QLabel("КОМАНДЫ")
        title.setObjectName("PageTitle")
        self.counter = QLabel("")
        self.counter.setObjectName("Dim")
        head.addWidget(title)
        head.addWidget(self.counter)
        head.addStretch(1)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Поиск команд…")
        self.search.setMinimumWidth(120)
        self.search.setMaximumWidth(300)
        self.search.textChanged.connect(self.refresh)
        self.extra = QComboBox()
        self.extra.addItem("Дополнительно", "all")
        self.extra.addItem("Только включённые", "enabled")
        self.extra.addItem("Только отключённые", "disabled")
        self.extra.currentIndexChanged.connect(self._on_filter)
        add = QPushButton("＋  Новая")
        add.setObjectName("Accent")
        add.clicked.connect(self.add_command)
        layout.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.locations = QListWidget()
        self.locations.setFixedWidth(170)
        for label in ("Команды", "Новая команда", "Горячие клавиши", "Плагины"):
            self.locations.addItem(label)
        self.locations.setCurrentRow(0)
        self.locations.itemClicked.connect(self._select_location)
        body.addWidget(self.locations)

        self.views = QStackedWidget()
        catalog = QWidget()
        right = QVBoxLayout(catalog)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(10)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search, 1)
        toolbar.addWidget(self.extra)
        toolbar.addWidget(add)
        right.addLayout(toolbar)
        self.table = QTreeWidget()
        self.table.setColumnCount(1)
        self.table.setHeaderHidden(True)
        self.table.setRootIsDecorated(False)
        self.table.setIndentation(26)
        self.table.setItemDelegate(CommandRowDelegate(accent, self.table))
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setStyleSheet("QTreeWidget { background: transparent; border: none; }")
        self.table.itemDoubleClicked.connect(lambda item, *_: self.edit_command() if item.parent() else None)
        self.table.itemClicked.connect(self._toggle_group)
        self.table.currentItemChanged.connect(lambda *_: self.refresh_hint())
        right.addWidget(self.table, 1)

        tools = QHBoxLayout()
        run = QPushButton("Старт")
        run.setObjectName("Accent")
        run.clicked.connect(self.run_selected)
        edit = QPushButton("Правка")
        edit.clicked.connect(self.edit_command)
        enable = QPushButton("Вкл/выкл")
        enable.clicked.connect(self.toggle_selected)
        dup = QPushButton("Копия")
        dup.clicked.connect(self.duplicate_command)
        delete = QPushButton("Удалить")
        delete.clicked.connect(self.delete_command)
        for b in (run, edit, enable, dup, delete):
            tools.addWidget(b)
        tools.addStretch(1)
        self.hint = QLabel("Раздел: все")
        self.hint.setObjectName("Dim")
        self.hint.hide()
        tools.addWidget(self.hint)
        right.addLayout(tools)
        self.views.addWidget(catalog)
        hotkeys = QWidget()
        hotbox = QVBoxLayout(hotkeys)
        hotbox.setContentsMargins(8, 8, 8, 8)
        heading = QLabel("ГОРЯЧИЕ КЛАВИШИ")
        heading.setObjectName("PageTitle")
        hotbox.addWidget(heading)
        for label, shortcut in (("Включить / выключить микрофон", "Ctrl + Shift + J"),
                                ("Отменить запрос / скрыть окно", "Esc"),
                                ("Отправить сообщение", "Enter")):
            row = QHBoxLayout()
            row.addWidget(QLabel(label)); row.addStretch(1)
            key = QLabel(shortcut)
            key.setStyleSheet("background: #333; border-radius: 6px; padding: 8px 12px;")
            row.addWidget(key); hotbox.addLayout(row)
        note = QLabel("Сочетания действуют в окне JARVIS. Ctrl+Shift+J действует в окне JARVIS.")
        note.setWordWrap(True); note.setObjectName("Dim")
        hotbox.addWidget(note); hotbox.addStretch(1)
        self.views.addWidget(hotkeys)
        self.editor = CommandEditor(store, accent)
        self.editor.saved.connect(self._save_editor)
        self.editor.cancelled.connect(self._cancel_editor)
        self.views.addWidget(self.editor)
        body.addWidget(self.views, 1)
        layout.addLayout(body, 1)

        self.refresh()

    # -- data -------------------------------------------------------------
    def refresh_locations(self) -> None:
        self.locations.setCurrentRow(0)
        self._location = None

    def refresh_locations_preserve(self) -> None:
        self.locations.setCurrentRow(0)
        self._location = None

    def _select_location(self, item) -> None:
        label = item.text()
        if label == "Новая команда":
            if self.views.currentWidget() is not self.editor:
                self.add_command()
            return
        if self.views.currentWidget() is self.editor and not self._can_leave_editor():
            self.locations.setCurrentRow(1)
            return
        if label == "Горячие клавиши":
            self.views.setCurrentIndex(1)
            return
        self.views.setCurrentIndex(0)
        if label == "Плагины":
            self._location = "Плагины"
        else:
            self._location = None
        self.refresh()

    def _on_filter(self) -> None:
        self._filter = self.extra.currentData() or "all"
        self.refresh()

    def refresh(self) -> None:
        from core.commands import normalize
        from PySide6.QtGui import QIcon
        text = normalize(self.search.text().strip())
        if self._location == "__hotkeys":
            base = [c for c in self.store.all_commands()
                    if any("hotkey" in str(a.get("id", "")) for a in c.actions)]
        elif self._location:
            base = self.store.by_location(self._location)
        else:
            base = self.store.all_commands()
        if text:
            base = [c for c in base if text in normalize(c.name) or text in normalize(c.phrase)]
        if self._filter == "enabled":
            base = [c for c in base if c.enabled]
        elif self._filter == "disabled":
            base = [c for c in base if not c.enabled]
        self._commands = base
        self.table.clear()
        groups: dict[str, list] = {}
        for cmd in base:
            groups.setdefault(cmd.location or "Прочее", []).append(cmd)
        icon = QIcon(icon_pixmap("commands", "#d9d9e8", 18))
        for loc, cmds in groups.items():
            top = QTreeWidgetItem(self.table, [loc])
            top.setFirstColumnSpanned(True)
            top.setFlags(Qt.ItemIsEnabled)
            for cmd in cmds:
                item = QTreeWidgetItem(top, [cmd.name])
                item.setData(0, Qt.UserRole, cmd.id)
                item.setData(0, Qt.UserRole + 1, cmd.enabled)
                item.setToolTip(0, cmd.phrase)
            top.setExpanded(bool(text))
        total = self.store.total()
        enabled = len(self.store.enabled_commands())
        self.counter.setText(f"{total} команд · {enabled} активно")
        self.refresh_hint()

    def _toggle_group(self, item, _column=0) -> None:
        if item.parent() is None:
            item.setExpanded(not item.isExpanded())

    def refresh_hint(self) -> None:
        self.hint.setText(f"Раздел: {self._location or 'все'}")

    def _selected(self):
        item = self.table.currentItem()
        if not item:
            return None
        cmd_id = item.data(0, Qt.UserRole)
        if not cmd_id:
            return None
        return next((c for c in self._commands if c.id == cmd_id), None)

    # -- operations -------------------------------------------------------
    def run_selected(self) -> None:
        cmd = self._selected()
        if cmd:
            self.run_command.emit(cmd)

    def toggle_selected(self) -> None:
        cmd = self._selected()
        if cmd:
            self.store.set_enabled(cmd.id, not cmd.enabled)
            self.refresh()

    def _can_leave_editor(self) -> bool:
        if not self.editor.is_dirty():
            return True
        answer = QMessageBox.question(self, "Несохранённые изменения",
            "Отменить несохранённые изменения команды?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _open_editor(self, command=None) -> None:
        if self.views.currentWidget() is self.editor and not self._can_leave_editor():
            return
        self.editor.open_command(command)
        self.views.setCurrentWidget(self.editor)
        self.locations.setCurrentRow(1)
        self.editor.name.setFocus()

    def edit_command(self) -> None:
        cmd = self._selected()
        if cmd:
            self._open_editor(cmd)

    def add_command(self) -> None:
        self._open_editor()

    def _save_editor(self) -> None:
        data = self.editor.payload()
        command = self.editor.command
        if command:
            self.store.update(command.id, data, data.get("location") or command.location)
        else:
            loc = data.pop("location", None) or (self.store.location_order[0] if self.store.location_order else "Новые")
            self.store.add(loc, data)
        self.views.setCurrentIndex(0)
        self.locations.setCurrentRow(0)
        self._location = None
        self.refresh()

    def _cancel_editor(self) -> None:
        if not self._can_leave_editor():
            return
        self.views.setCurrentIndex(0)
        self.locations.setCurrentRow(0)
        self._location = None
        self.refresh()

    def duplicate_command(self) -> None:
        cmd = self._selected()
        if not cmd:
            return
        import copy
        data = copy.deepcopy(cmd.data)
        data.pop("id", None)
        data["name"] = cmd.name + " (копия)"
        self.store.add(cmd.location, data)
        self.refresh()

    def delete_command(self) -> None:
        cmd = self._selected()
        if not cmd:
            return
        if QMessageBox.question(self, "Удалить команду", f"Удалить «{cmd.name}»?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.store.delete(cmd.id)
            self.refresh()
