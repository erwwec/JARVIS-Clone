"""Per-user Windows profile and atomic JSON persistence."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RUNTIME_DIR = ROOT / "runtime"


class SettingsError(RuntimeError):
    pass


def appdata_dir() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    path = root / "AMBIONYS" / "JARVIS Windows" / "profile"
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        raise SettingsError(f"Не удалось создать папку профиля: {path}") from None
    return path


def atomic_write(path: Path, raw: bytes) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except OSError:
        raise SettingsError(f"Не удалось сохранить {path}. Проверьте права записи и свободное место.") from None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def write_json(path: Path, data: dict) -> bytes:
    raw = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    atomic_write(path, raw)
    return raw


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Ожидается объект JSON")
    return value


class Settings:
    def __init__(self) -> None:
        self.path = appdata_dir() / "jarvis_settings.json"
        try:
            defaults = read_object(DATA_DIR / "jarvis_settings_seed.json")
            saved = read_object(self.path) if self.path.exists() else {}
            # Earlier releases stored opacity under the old transparency key.
            old_opacity = saved.pop("window_transparency", 100)
            if "glass_transparency" not in saved and type(old_opacity) is int and 0 <= old_opacity < 100:
                saved["glass_transparency"] = 100 - old_opacity
            self._data = defaults | saved
        except (OSError, ValueError):
            raise SettingsError(f"Не удалось прочитать настройки профиля: {self.path}") from None

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value, save=True) -> None:
        if self._data.get(key) == value:
            return
        if save:
            self.update({key: value})
        else:
            self._data[key] = value

    def update(self, values: dict) -> None:
        next_data = self._data | values
        write_json(self.path, next_data)
        self._data = next_data

    def as_dict(self) -> dict:
        return self._data.copy()


def seed_commands_file() -> Path:
    target = appdata_dir() / "jarvis_commands.json"
    if not target.exists():
        atomic_write(target, (DATA_DIR / "jarvis_commands_user.json").read_bytes())
    return target
