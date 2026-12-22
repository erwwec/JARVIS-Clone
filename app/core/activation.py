"""Verify offline licenses bound to a pseudonymous Windows device ID."""
from __future__ import annotations

import hashlib
import platform
import socket
import time
from typing import Any

from .public_keys import ACTIVATION_PUBLIC
from .settings import appdata_dir, atomic_write
from .signatures import SignatureError, read_signed

PRODUCT = "JARVIS-Windows"


def hardware_id() -> str:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as registry:
            guid, _ = winreg.QueryValueEx(registry, "MachineGuid")
    except OSError:
        raise SignatureError("Не удалось прочитать идентификатор установки Windows.") from None
    if not isinstance(guid, str) or not guid.strip():
        raise SignatureError("Установка Windows не предоставила идентификатор устройства.")
    return hashlib.sha256((PRODUCT + "|" + guid.strip().lower()).encode("utf-8")).hexdigest()


def request_data(hwid: str, include_name: bool = False) -> dict:
    request: dict[str, Any] = {"v": 1, "product": PRODUCT, "purpose": "request", "hwid": hwid}
    if include_name:
        request.update(host=socket.gethostname()[:80], os=f"Windows {platform.release()}"[:80])
    return request


def license_path():
    return appdata_dir() / "activation.json"


def verify(raw: bytes, hwid: str, *, public_key: str = ACTIVATION_PUBLIC, now=None) -> dict:
    content = read_signed(raw, public_key, "license")
    if content.get("hwid") != hwid:
        raise SignatureError("Лицензия выпущена для другого устройства.")
    issued, expires = content.get("iat"), content.get("exp")
    current = int(time.time()) if now is None else now
    if type(issued) is not int or type(expires) is not int or not issued < expires:
        raise SignatureError("Некорректный срок действия лицензии.")
    if issued > current + 300:
        raise SignatureError("Проверьте системное время Windows.")
    if expires <= current:
        raise SignatureError("Срок лицензии истёк. Запросите продление через бота.")
    return content


def install(raw: bytes, hwid: str):
    verify(raw, hwid)
    atomic_write(license_path(), raw)


def activated(hwid: str) -> bool:
    try:
        verify(license_path().read_bytes(), hwid)
        return True
    except (OSError, SignatureError):
        return False
