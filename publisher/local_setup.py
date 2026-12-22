"""Start the reversible local polling service with securely supplied credentials."""
from __future__ import annotations
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import urllib.error
import urllib.request

BASE = Path(__file__).resolve().parent
UNIT = "jarvis-activator"


def _bot_request(token: str, method: str):
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", timeout=12) as r:
            result = json.load(r)
        if not result.get("ok"):
            raise ValueError
        return result["result"]
    except Exception:
        raise RuntimeError("Telegram не принял токен или недоступен. Проверьте соединение.") from None


def start_local(token: str, key: Path, directory: Path):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}", token):
        raise ValueError("Введите обычный Bot API-токен от @BotFather.")
    if _bot_request(token, "getMe").get("username", "").lower() != "activator_jarvis_bot":
        raise ValueError("Токен принадлежит другому боту.")
    if _bot_request(token, "getWebhookInfo").get("url"):
        raise ValueError("У бота уже настроен webhook. Он сохранён.")
    if not key.is_file():
        raise ValueError("Ключ активации не найден.")
    node = shutil.which("node")
    if not node or not shutil.which("systemd-run"):
        raise ValueError("Для запуска нужны Node.js 22+ и пользовательский systemd.")
    if not (BASE / "node_modules" / "@noble" / "ed25519").is_dir():
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=BASE, check=True)

    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    config = directory / "local.json"
    claim = secrets.token_urlsafe(22)
    temporary = directory / "local.next.json"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump({"token": token, "key": str(key.resolve()), "claim": claim}, out)
    active = subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT + ".service"]).returncode == 0
    if active:
        subprocess.run(["systemctl", "--user", "stop", UNIT + ".service"], check=True)
    temporary.replace(config)
    subprocess.run(["systemd-run", "--user", "--collect", "--unit=" + UNIT,
                    "--property=UMask=0077", "--property=Restart=on-failure", "--property=RestartSec=10s",
                    node, str(BASE / "local.js"), str(config)], check=True)
    return claim


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    token = getpass.getpass("Bot API-токен (скрытый ввод): ").strip()
    code = start_local(token, args.key, args.data)
    print("Для первого запуска отправьте своему боту в личку /claim " + code)
