import ctypes
from pathlib import Path
import sys

try:
    from core.updater import apply_update
    apply_update(Path(sys.argv[1]), int(sys.argv[2]))
except Exception:
    ctypes.windll.user32.MessageBoxW(None, "Обновление не установлено. Откройте JARVIS и повторите проверку.",
                                     "JARVIS Windows", 0x10)
