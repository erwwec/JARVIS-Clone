import ctypes
import sys

try:
    from main import main
    exit_code = main()
except Exception:
    ctypes.windll.user32.MessageBoxW(None, "Не удалось запустить JARVIS. Проверьте целостность установки.",
                                     "JARVIS Windows", 0x10)
    exit_code = 1
sys.exit(exit_code)
