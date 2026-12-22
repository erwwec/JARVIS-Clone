# -*- coding: utf-8 -*-
"""Compact chat history, with a persistent sidebar and a conversation preview."""
from __future__ import annotations

from datetime import datetime, date, timedelta
from PySide6.QtCore import Qt, Signal, QSize, QRectF
from PySide6.QtGui import QIcon, QPainter, QPen, QColor, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QInputDialog, QLabel, QMenu,
                               QMessageBox, QPushButton, QScrollArea, QTextEdit,
                               QVBoxLayout, QWidget)


class ChatButton(QPushButton):
    """A single-line accessible title that elides without resizing its parent."""
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.full_text = text
        self.setToolTip(text)
        self.setObjectName('HistoryChat')
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(0)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.ElideRight, max(1, self.width() - 20)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


class HistoryPage(QWidget):
    open_chat = Signal(str)
    show_chat = Signal()
    new_chat = Signal()
    clear_current = Signal()

    def __init__(self, history, accent: str = '#6436ff', parent=None) -> None:
        super().__init__(parent)
        self.history = history
        self.setObjectName('HistoryPage')
        self.setStyleSheet('''
            QWidget#HistoryPage { background: transparent; }
            QWidget#HistorySidebar { border-right: 1px solid #343438; }
            QLabel#HistoryTitle { color: #dddddf; font-size: 24px; font-weight: 600; }
            QLabel#HistoryGroup { color: #929297; font-size: 11px; padding: 0 4px; }
            QLabel#HistoryPreviewTitle { color: #e6e6e8; font-size: 16px; font-weight: 600; }
            QLabel#HistoryHint { color: #97979e; font-size: 12px; }
            QPushButton#HistoryNew { text-align: left; background: #303030; color: #dedede;
                border: 1px solid #474747; border-radius: 7px; padding: 6px 10px; font-size: 12px; }
            QPushButton#HistoryNew:hover { background: #414141; }
            QPushButton#HistoryChat { text-align: left; background: transparent; color: #cfcfd2;
                border: none; border-radius: 5px; padding: 6px 8px; font-size: 12px; }
            QPushButton#HistoryChat:hover { background: #303030; color: white; }
            QPushButton#HistoryChat:checked { background: #343434; color: white; }
            QPushButton#HistoryMore { background: transparent; border: none; border-radius: 5px;
                color: #bcbcc0; padding: 0; font-size: 18px; }
            QPushButton#HistoryMore:hover { background: #3b3b3b; color: white; }
            QPushButton#HistoryOpen { background: #333333; border: 1px solid #464646;
                border-radius: 6px; padding: 7px 14px; color: #e5e5e8; font-size: 12px; }
            QPushButton#HistoryOpen:hover { background: #444444; }
            QTextEdit#HistoryPreview { background: transparent; border: none; padding: 0;
                font-size: 13px; color: #d5d5d9; }
        ''')
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 7, 24, 16)
        root.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName('HistorySidebar')
        sidebar.setFixedWidth(210)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 14, 0)
        side.setSpacing(8)
        title = QLabel('История')
        title.setObjectName('HistoryTitle')
        side.addWidget(title)
        self.new_btn = QPushButton('Новый чат')
        # Draw the small circled plus ourselves so it looks the same on Windows
        # even when a font has no matching Unicode symbol.
        mark = QPixmap(32, 32)
        mark.fill(Qt.transparent)
        painter = QPainter(mark)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor('#c7c7ca'), 1.6))
        painter.drawEllipse(QRectF(3, 3, 26, 26))
        painter.drawLine(16, 9, 16, 23)
        painter.drawLine(9, 16, 23, 16)
        painter.end()
        self.new_btn.setIcon(QIcon(mark))
        self.new_btn.setIconSize(QSize(16, 16))
        self.new_btn.setObjectName('HistoryNew')
        self.new_btn.setCursor(Qt.PointingHandCursor)
        self.new_btn.clicked.connect(self.new_chat.emit)
        side.addWidget(self.new_btn)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet('QScrollArea { background: transparent; border: none; }')
        self.items = QWidget()
        self.item_layout = QVBoxLayout(self.items)
        self.item_layout.setContentsMargins(0, 8, 0, 0)
        self.item_layout.setSpacing(2)
        self.scroll.setWidget(self.items)
        side.addWidget(self.scroll, 1)
        root.addWidget(sidebar)

        content = QWidget()
        right = QVBoxLayout(content)
        # Keep the preview header below the main window controls.
        right.setContentsMargins(24, 55, 0, 0)
        right.setSpacing(10)
        header = QHBoxLayout()
        self.preview_title = QLabel('Выберите диалог')
        self.preview_title.setObjectName('HistoryPreviewTitle')
        self.preview_title.setWordWrap(True)
        header.addWidget(self.preview_title, 1)
        self.open_btn = QPushButton('Открыть чат')
        self.open_btn.setObjectName('HistoryOpen')
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self.show_chat.emit)
        header.addWidget(self.open_btn)
        right.addLayout(header)
        hint = QLabel('История сообщений')
        hint.setObjectName('HistoryHint')
        right.addWidget(hint)
        self.preview = QTextEdit()
        self.preview.setObjectName('HistoryPreview')
        self.preview.setReadOnly(True)
        right.addWidget(self.preview, 1)
        root.addWidget(content, 1)
        self.refresh()

    @staticmethod
    def _date_group(chat):
        try:
            day = datetime.fromisoformat(str(chat.get('created', ''))).date()
        except ValueError:
            return 'Ранее'
        today = date.today()
        if day == today:
            return 'Сегодня'
        if day == today - timedelta(days=1):
            return 'Вчера'
        return 'Ранее'

    def refresh(self) -> None:
        while self.item_layout.count():
            item = self.item_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        chats = list(self.history.chats)
        groups = [('Закреплённые', [c for c in chats if c.get('pinned')])]
        for label in ('Сегодня', 'Вчера', 'Ранее'):
            groups.append((label, [c for c in chats if not c.get('pinned') and self._date_group(c) == label]))
        for label, entries in groups:
            if not entries:
                continue
            group = QLabel(label)
            group.setObjectName('HistoryGroup')
            group.setContentsMargins(0, 10, 0, 2)
            self.item_layout.addWidget(group)
            for chat in entries:
                self._add_chat(chat)
        self.item_layout.addStretch(1)
        self._show_current()

    def _add_chat(self, chat):
        chat_id = str(chat.get('id', ''))
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        button = ChatButton(str(chat.get('title') or 'Новый диалог'))
        button.setCheckable(True)
        button.setChecked(chat_id == self.history.active)
        button.clicked.connect(lambda _checked=False, cid=chat_id: self._select(cid))
        layout.addWidget(button, 1)
        more = QPushButton('⋯')
        more.setObjectName('HistoryMore')
        more.setToolTip('Действия с диалогом')
        more.setAccessibleName('Действия с диалогом')
        more.setCursor(Qt.PointingHandCursor)
        more.setFixedSize(28, 30)
        more.clicked.connect(lambda _checked=False, c=chat, b=more: self._menu(c, b))
        layout.addWidget(more)
        self.item_layout.addWidget(row)

    def _select(self, chat_id):
        if not any(c.get('id') == chat_id for c in self.history.chats):
            return
        self.history.active = chat_id
        self.history.save()
        self.open_chat.emit(chat_id)
        self.refresh()

    def _show_current(self):
        chat = self.history.current()
        title = str(chat.get('title') or 'Новый диалог')
        self.preview_title.setText(title)
        events = chat.get('events') or []
        lines = [str(e.get('text', '')) for e in events if e.get('type') == 'line']
        self.preview.setPlainText('\n\n'.join(lines) if lines else 'В этом диалоге пока нет сообщений.')

    def _menu(self, chat, button):
        menu = QMenu(self)
        pin = menu.addAction('Открепить' if chat.get('pinned') else 'Закрепить')
        rename = menu.addAction('Переименовать')
        clear = menu.addAction('Очистить сообщения') if chat.get('id') == self.history.active else None
        menu.addSeparator()
        delete = menu.addAction('Удалить диалог')
        choice = menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        if choice is None:
            return
        if choice == pin:
            chat['pinned'] = not bool(chat.get('pinned'))
            self.history.save(); self.refresh()
        elif choice == rename:
            value, ok = QInputDialog.getText(self, 'Переименовать диалог', 'Название:', text=str(chat.get('title') or ''))
            if ok and value.strip():
                chat['title'] = value.strip()[:100]
                self.history.save(); self.refresh()
        elif clear is not None and choice == clear:
            if QMessageBox.question(self, 'Очистить диалог', 'Удалить все сообщения этого диалога?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.clear_current.emit()
        elif choice == delete:
            if QMessageBox.question(self, 'Удалить диалог', 'Удалить этот диалог и все его сообщения?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            was_active = chat.get('id') == self.history.active
            self.history.chats.remove(chat)
            if not self.history.chats:
                self.history.new_chat()
            elif was_active:
                self.history.active = self.history.chats[0]['id']
            self.history.save()
            if was_active:
                self.open_chat.emit(self.history.active)
            self.refresh()
