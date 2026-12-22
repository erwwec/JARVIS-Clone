# -*- coding: utf-8 -*-
"""Action execution for the command catalog (Windows)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable

from .settings import RUNTIME_DIR

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    shell32 = ctypes.windll.shell32

# --------------------------------------------------------------------------
# keyboard / mouse input
# --------------------------------------------------------------------------
INPUT_KEYBOARD = 1
INPUT_MOUSE = 0
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "shift": 0x10,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "menu": 0x12, "pause": 0x13,
    "capslock": 0x14, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "pageup": 0x21,
    "pagedown": 0x22, "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E, "del": 0x2E,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C, "apps": 0x5D,
    "num0": 0x60, "num1": 0x61, "num2": 0x62, "num3": 0x63, "num4": 0x64,
    "num5": 0x65, "num6": 0x66, "num7": 0x67, "num8": 0x68, "num9": 0x69,
    "multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "numlock": 0x90, "scrolllock": 0x91, "volume_mute": 0xAD, "volume_down": 0xAE,
    "volume_up": 0xAF, "media_next": 0xB0, "media_prev": 0xB1, "media_stop": 0xB2,
    "media_play": 0xB3, "semicolon": 0xBA, "equals": 0xBB, "comma": 0xBC,
    "minus": 0xBD, "period": 0xBE, "slash": 0xBF, "backtick": 0xC0,
    "lbracket": 0xDB, "backslash": 0xDC, "rbracket": 0xDD, "quote": 0xDE,
}
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK[_c] = ord(_c.upper())
for _d in "0123456789":
    VK[_d] = ord(_d)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("union", _INPUTUNION)]


def _key_event(vk: int, up: bool = False) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.dwFlags = KEYEVENTF_KEYUP if up else 0
    return inp


def press_combo(combo: str) -> None:
    tokens = [t.strip().lower() for t in combo.replace(" ", "").split("+") if t.strip()]
    vks: list[int] = []
    for tok in tokens:
        if len(tok) == 1 and tok in VK:
            vks.append(VK[tok])
        elif tok in VK:
            vks.append(VK[tok])
    if not vks:
        return
    events = [(_key_event(v), False) for v in vks]
    events += [(_key_event(v), True) for v in reversed(vks)]
    arr = (INPUT * len(events))()
    for i, (inp, _) in enumerate(events):
        arr[i] = inp
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def send_text(text: str) -> None:
    for ch in text:
        code = ord(ch)
        down = INPUT()
        down.type = INPUT_KEYBOARD
        down.union.ki.wVk = 0
        down.union.ki.wScan = code
        down.union.ki.dwFlags = KEYEVENTF_UNICODE
        up = INPUT()
        up.type = INPUT_KEYBOARD
        up.union.ki.wVk = 0
        up.union.ki.wScan = code
        up.union.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
        arr = (INPUT * 2)(down, up)
        user32.SendInput(2, arr, ctypes.sizeof(INPUT))
    time.sleep(0.02)


def click_left() -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.03)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _foreground_window():
    hwnd = user32.GetForegroundWindow()
    return hwnd


def _find_command_sound(name: str, voice_pack: str = "") -> Path | None:
    base = Path(name.replace("\\", "/")).name
    if not base:
        return None
    candidates = []
    if voice_pack:
        candidates.append(RUNTIME_DIR / "packs" / Path(voice_pack).name / base)
    candidates.append(RUNTIME_DIR / "packs" / "Джарвис" / base)
    packs = RUNTIME_DIR / "packs"
    if packs.exists():
        candidates += sorted(packs.glob(f"*/{base}"))
    for p in candidates:
        if p.exists():
            return p
    return None


CATALOG_URLS = {
    "telegram": "tg://",
    "yandex-music": "https://music.yandex.ru",
    "youtube-music": "https://music.youtube.com",
    "whatsapp": "https://web.whatsapp.com",
    "discord": "https://discord.com/app",
    "steam": "steam://open/main",
    "spotify": "https://open.spotify.com",
}

ALIASES = {
    "yandex music": "yandex-music",
    "яндекс музыка": "yandex-music",
    "телеграм": "telegram",
    "youtube music": "youtube-music",
}


def _windows_default_browser_command() -> list[str]:
    """Read the current user's HTTPS association and launch it without a URL.

    Using an HTTP URL here would force a page instead of the browser's normal
    startup behavior. Never modify the association or substitute Edge/Google.
    """
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as key:
        prog_id, _ = winreg.QueryValueEx(key, "ProgId")
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, str(prog_id) + r"\shell\open\command") as key:
        command, _ = winreg.QueryValueEx(key, None)
    command = os.path.expandvars(str(command))
    # Use Windows' own command-line parser, not shlex (whose rules differ).
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    parse = shell.CommandLineToArgvW
    parse.argtypes = [wt.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    parse.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    count = ctypes.c_int()
    ptr = parse(command, ctypes.byref(count))
    if not ptr:
        raise OSError("Не удалось разобрать команду браузера")
    try:
        args = [ptr[i] for i in range(count.value)]
    finally:
        kernel.LocalFree(ptr)
    # Remove only URL substitution arguments; preserve browser-specific flags.
    args = [a for a in args if a.lower() not in ("%1", "%l", "%*")]
    if not args or not args[0] or any(x in args[0] for x in ("%1", "%L", "%l", "%*")):
        raise OSError("Не найдена программа браузера по умолчанию")
    if any(any(x in a for x in ("%1", "%L", "%l", "%*")) for a in args[1:]):
        raise OSError("Нестандартная команда браузера: нельзя запустить без адреса")
    return args


class ActionRunner:
    """Executes command action lists. Callbacks are supplied by the app layer."""

    def __init__(self, settings, on_sound: Callable[[Path], None] | None = None,
                 on_say: Callable[[str], None] | None = None,
                 on_minimize=None, on_timer=None, on_report=None) -> None:
        self.settings = settings
        self.on_sound = on_sound
        self.on_say = on_say
        self.on_minimize = on_minimize
        self.on_timer = on_timer
        self.on_report = on_report

    # -- entry ------------------------------------------------------------
    def run_command(self, command) -> list[str]:
        results: list[str] = []
        for action in command.actions:
            try:
                msg = self.run_action(action)
            except Exception as exc:  # a broken action must not kill the turn
                msg = f"Ошибка: {exc}"
            if msg:
                results.append(msg)
        return results

    def run_action(self, action: dict[str, Any]) -> str:
        aid = str(action.get("id") or action.get("name") or "")
        value = str(action.get("value") or "")
        handler = getattr(self, f"act_{aid}", None)
        if handler is None:
            return f"Неизвестное действие: {aid}"
        return handler(value) or ""

    # -- actions ----------------------------------------------------------
    def act_sound_playstream(self, value: str) -> str:
        path = _find_command_sound(value, str(self.settings.get("selected_voice", "")))
        if path and self.on_sound:
            self.on_sound(path)
            return ""
        return ""

    def act_command_sound(self, value: str) -> str:
        return self.act_sound_playstream(value)

    def act_keyboard_hotkey(self, value: str) -> str:
        press_combo(value)
        return ""

    def act_inputkeys_send(self, value: str) -> str:
        send_text(value)
        return ""

    def act_mouse_leftclick(self, value: str = "") -> str:
        click_left()
        return ""

    def _open_browser(self, url: str = "") -> None:
        selected = str(self.settings.get("profile_browser", "Браузер Windows"))
        names = {"Google Chrome": "chrome.exe", "Microsoft Edge": "msedge.exe", "Firefox": "firefox.exe"}
        if selected in ("Системный браузер", "Браузер Windows"):
            if url:
                if not webbrowser.open(url):
                    raise OSError("Windows не смогла открыть ссылку")
            else:
                subprocess.Popen(_windows_default_browser_command(), shell=False)
            return
        exe = names.get(selected)
        if not exe:
            raise OSError("Неизвестный выбранный браузер: " + selected)
        import winreg
        path = None
        key_path = r"Software\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, key_path) as key:
                    candidate, _ = winreg.QueryValueEx(key, None)
                    candidate = os.path.expandvars(str(candidate).strip().strip('"'))
                    if Path(candidate).is_file():
                        path = candidate
                        break
            except OSError:
                continue
        if not path:
            folders = {
                "Firefox": ("Mozilla Firefox",),
                "Google Chrome": ("Google", "Chrome", "Application"),
                "Microsoft Edge": ("Microsoft", "Edge", "Application"),
            }
            path = shutil.which(exe)
            for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                directory = os.environ.get(variable)
                if not directory or path:
                    continue
                candidate = Path(directory, *folders[selected], exe)
                if candidate.is_file():
                    path = str(candidate)
        if not path:
            raise OSError(f"Браузер {selected} не найден. Проверьте, что он установлен")
        subprocess.Popen([path] + ([url] if url else []), shell=False)

    def act_browser_open_default(self, value: str = "") -> str:
        try:
            self._open_browser()
            return "Запускаю выбранный браузер"
        except (OSError, AttributeError, ImportError) as exc:
            return f"Не удалось запустить браузер: {exc}"

    def act_launch_openurl(self, value: str) -> str:
        if value:
            try:
                self._open_browser(value)
            except (OSError, AttributeError, ImportError) as exc:
                return f"Не удалось открыть ссылку: {exc}"
        return ""

    def act_launch_command_line(self, value: str) -> str:
        if value:
            argv = __import__("shlex").split(value, posix=False)
            if argv[:1] == ["start"] and len(argv) == 2:
                os.startfile(argv[1])
            else:
                subprocess.Popen(value, shell=False)
        return ""

    def act_music_play(self, _value: str) -> str:
        selected = self.settings.get("profile_music", "Автоматически")
        if selected == "Spotify":
            return self.act_catalog_open("spotify")
        if selected == "Яндекс Музыка":
            return self.act_catalog_open("yandex-music")
        return self.act_media_play_pause()

    def act_catalog_open(self, value: str) -> str:
        key = ALIASES.get(value.strip().lower(), value.strip().lower())
        if key == "spotify":
            try:
                os.startfile("spotify:")
            except OSError:
                return "Не удалось открыть Spotify. Проверьте, что установлено приложение Spotify."
            return "Открываю приложение Spotify."
        target = CATALOG_URLS.get(key, value)
        if target.startswith(("http://", "https://")):
            return self.act_launch_openurl(target)
        if target.startswith(("tg:", "steam:")):
            webbrowser.open(target)
        else:
            os.startfile(target)
        return ""

    def act_catalog_close(self, value: str) -> str:
        return "Закрытие приложений через каталог пока недоступно"

    def act_media_stop(self, value: str = "") -> str:
        # Dedicated stop key: unlike play/pause it will not resume a paused track.
        # Applications choose whether to honor Windows media keys.
        press_combo("media_stop")
        return "Отправлена команда остановки плееру"

    def act_media_next(self, value: str = "") -> str:
        press_combo("media_next")
        return ""

    def act_media_previous(self, value: str = "") -> str:
        press_combo("media_prev")
        return ""

    def act_media_play_pause(self, value: str = "") -> str:
        press_combo("media_play")
        return ""

    def act_media_seek_seconds(self, value: str) -> str:
        return "Перемотка недоступна для текущего плеера"

    def act_media_seek_percent(self, value: str) -> str:
        return "Перемотка недоступна для текущего плеера"

    def act_media_miniplayer(self, value: str = "") -> str:
        return "Мини-плеер пока недоступен"

    def act_media_fullscreen(self, value: str = "") -> str:
        press_combo("f")
        return ""

    def act_window_minimize(self, value: str = "") -> str:
        user32.ShowWindow(_foreground_window(), 6)
        return ""

    def act_window_maximize(self, value: str = "") -> str:
        user32.ShowWindow(_foreground_window(), 3)
        return ""

    def act_window_normalize(self, value: str = "") -> str:
        user32.ShowWindow(_foreground_window(), 9)
        return ""

    def act_window_close(self, value: str = "") -> str:
        user32.PostMessageW(_foreground_window(), 0x0010, 0, 0)
        return ""

    def act_window_switch(self, value: str = "") -> str:
        press_combo("alt+tab")
        return ""

    def act_window_undo(self, value: str = "") -> str:
        press_combo("ctrl+z")
        return ""

    def act_window_redo(self, value: str = "") -> str:
        press_combo("ctrl+y")
        return ""

    def act_system_lock_screen(self, value: str = "") -> str:
        user32.LockWorkStation()
        return ""

    def act_system_sleep(self, value: str = "") -> str:
        ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
        return ""

    def act_system_monitor_off(self, value: str = "") -> str:
        user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)
        return ""

    def act_system_diagnostics(self, value: str = "") -> str:
        subprocess.Popen(["dxdiag.exe"], shell=False)
        return "Запускаю диагностику системы"

    def act_system_status(self, value: str = "") -> str:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        mem = MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        uptime = kernel32.GetTickCount64() / 1000
        hours, rem = divmod(int(uptime), 3600)
        minutes = rem // 60
        total_gb = mem.ullTotalPhys / (1024 ** 3)
        free_gb = mem.ullAvailPhys / (1024 ** 3)
        return (f"Загрузка памяти {mem.dwMemoryLoad}% · {free_gb:.1f} из {total_gb:.1f} ГБ свободно · "
                f"аптайм {hours} ч {minutes} мин")

    def act_sound_setvol(self, value: str) -> str:
        try:
            target = max(0, min(100, int(float(value))))
        except ValueError:
            return ""
        for _ in range(abs(target - 50) // 2):
            press_combo("volume_up" if target > 50 else "volume_down")
        return ""

    def act_sound_mute(self, value: str = "") -> str:
        press_combo("volume_mute")
        return ""

    def act_voice_say(self, value: str) -> str:
        if self.on_say and value:
            self.on_say(value)
        return ""

    def act_plugin_execute(self, value: str) -> str:
        return "Плагин недоступен в клоне"

    def act_command_report_errors(self, value: str) -> str:
        if self.on_report:
            self.on_report()
        return ""

    def act_workspace_volume(self, value: str) -> str:
        return self.act_sound_setvol(value)

    def act_workspace_timer(self, value: str) -> str:
        minutes = max(1, min(720, int(float(value))))
        if self.on_timer:
            self.on_timer(minutes)
        return f"Таймер: {minutes} мин"

    def act_workspace_wallpaper(self, value: str) -> str:
        if value and Path(value).exists():
            user32.SystemParametersInfoW(20, 0, value, 3)
            return "Обои обновлены"
        return ""

    def act_workspace_brightness(self, value: str) -> str:
        try:
            level = max(0, min(100, int(float(value))))
        except ValueError:
            return ""
        cmd = (f"powershell -NoProfile -Command \"(Get-WmiObject -Namespace root/WMI "
               f"-Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})\"")
        subprocess.Popen(cmd, shell=True, creationflags=0x08000000)
        return f"Яркость: {level}%"

    def act_workspace_dnd(self, value: str) -> str:
        return ""

    def act_workspace_minimize_jarvis(self, value: str) -> str:
        if self.on_minimize:
            self.on_minimize()
        return ""

    def act_workspace_minimize(self, value: str) -> str:
        return self.act_window_minimize()

    def act_workspace_begin(self, value: str) -> str:
        return ""

    def act_workspace_restore(self, value: str) -> str:
        return ""

    def act_workspace_close_apps(self, value: str) -> str:
        return ""

    def act_workspace_brown_noise(self, value: str) -> str:
        return ""

    def act_workspace_window(self, value: str) -> str:
        return ""
