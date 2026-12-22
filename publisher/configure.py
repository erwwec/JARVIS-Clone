"""Deploy to Telegram Serverless using a hidden CLI token input."""
from __future__ import annotations
import argparse
import getpass
import os
from pathlib import Path
import re
import subprocess


def deploy(key: Path, owner: int, token: str):
    directory = Path(__file__).resolve().parent
    seed = key.read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{64}", seed):
        raise ValueError("Некорректный ключ активации.")
    if not 0 < owner < 2**53:
        raise ValueError("Некорректный Telegram ID.")
    if not re.fullmatch(r"app[0-9]+:[A-Za-z0-9_-]+", token):
        raise ValueError("Нужен CLI Access из Serverless, формат app<id>:<secret>.")

    state = directory / ".tgcloud"
    state.mkdir(mode=0o700, exist_ok=True)
    if os.name != "nt":
        state.chmod(0o700)
    settings = directory / "tgcloud" / "lib" / "installation.js"
    # This private module goes only to the authenticated Telegram backend.
    fd = os.open(settings, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(f'export const owner = {owner};\nexport const seed = "{seed}";\n')
    try:
        if not (directory / "node_modules" / "@tgcloud" / "cli").is_dir():
            subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=directory, check=True)
        subprocess.run(["npm", "run", "build"], cwd=directory, check=True)
        env = os.environ | {"TGCLOUD_TOKEN": token}
        for command in (["push"], ["migrate", "--safe", "--yes"], ["webhook"]):
            subprocess.run(["npx", "--no-install", "tgcloud", *command], cwd=directory, env=env, check=True)
    finally:
        settings.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", required=True, type=Path, help="private activation.key")
    parser.add_argument("--owner", type=int, help="numeric Telegram ID of the owner")
    args = parser.parse_args()
    owner = args.owner or int(input("Telegram ID владельца: ").strip())
    token = getpass.getpass("Telegram Serverless → CLI Access (скрытый ввод): ").strip()
    deploy(args.key, owner, token)


if __name__ == "__main__":
    main()
