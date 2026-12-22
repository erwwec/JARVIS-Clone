"""Download only signed, versioned installers from the configured GitHub release."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import requests

from .build_info import REPOSITORY, VERSION
from .public_keys import UPDATES_PUBLIC
from .settings import ROOT, appdata_dir, atomic_write
from .signatures import SignatureError, read_signed

BASE_URL = f"https://github.com/{REPOSITORY}/releases"
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
MAX_INSTALLER = 1024 ** 3


def version_tuple(text: str):
    if not isinstance(text, str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", text):
        raise ValueError("Некорректная версия.")
    return tuple(map(int, text.split(".")))


def validate_manifest(raw, public_key=UPDATES_PUBLIC):
    manifest = read_signed(raw, public_key, "update")
    version = manifest.get("version")
    version_tuple(version)
    if manifest.get("file") != f"JARVIS-Setup-{version}-x64.exe":
        raise ValueError("Неверное имя установщика.")
    if type(manifest.get("size")) is not int or not 0 < manifest["size"] <= MAX_INSTALLER:
        raise ValueError("Некорректный размер установщика.")
    digest = manifest.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Некорректная контрольная сумма.")
    return manifest


def _download(session, url, output, limit):
    with session.get(url, stream=True, timeout=(10, 60)) as response:
        response.raise_for_status()
        origin = urlsplit(response.url)
        if origin.scheme != "https" or origin.hostname not in HOSTS:
            raise OSError("Недоверенный адрес обновления.")
        total = 0
        for chunk in response.iter_content(262144):
            total += len(chunk)
            if total > limit:
                raise OSError("Сервер вернул файл сверх ожидаемого размера.")
            output.write(chunk)


def verify_installer(path, manifest):
    if path.stat().st_size != manifest["size"]:
        raise ValueError("Размер установщика не совпал.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest["sha256"]:
            raise ValueError("Подпись обновления не соответствует установщику.")


def check_and_stage():
    import io
    with requests.Session() as session:
        body = io.BytesIO()
        try:
            _download(session, BASE_URL + "/latest/download/update.json", body, 32768)
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                return None
            raise
        raw = body.getvalue()
        info = validate_manifest(raw)
        if version_tuple(info["version"]) <= version_tuple(VERSION):
            return None

        folder = appdata_dir() / "updates" / info["version"]
        folder.mkdir(parents=True, exist_ok=True)
        installer = folder / info["file"]
        if installer.is_file():
            try:
                verify_installer(installer, info)
            except (OSError, ValueError):
                pass
            else:
                atomic_write(folder / "update.json", raw)
                return folder, info["version"]

        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as target:
                temp = Path(target.name)
                address = f"{BASE_URL}/download/v{info['version']}/{info['file']}"
                _download(session, address, target, info["size"])
            verify_installer(temp, info)
            temp.replace(installer)
            atomic_write(folder / "update.json", raw)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return folder, info["version"]


def schedule_install(folder):
    subprocess.Popen([sys.executable, str(ROOT / "apply_update.pyw"), str(folder), str(os.getpid())],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)


def apply_update(folder: Path, parent: int):
    import ctypes
    from ctypes import wintypes
    profile_updates = (appdata_dir() / "updates").resolve()
    if folder.resolve().parent != profile_updates:
        raise ValueError("Некорректная папка обновления.")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, parent)
    if handle:
        try:
            if kernel.WaitForSingleObject(handle, 45000) != 0:
                raise OSError("Не дождались завершения JARVIS.")
        finally:
            kernel.CloseHandle(handle)
    info = validate_manifest((folder / "update.json").read_bytes())
    if info["version"] != folder.name or version_tuple(info["version"]) <= version_tuple(VERSION):
        raise ValueError("Проверка версии обновления не пройдена.")
    executable = folder / info["file"]
    verify_installer(executable, info)
    result = subprocess.run([str(executable), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RESTARTJARVIS"])
    if result.returncode:
        raise OSError("Установщик завершился с ошибкой.")
