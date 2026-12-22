"""Create per-project signing keys and issue licenses/manifest signatures locally."""
import argparse
import base64
import hashlib
import json
import os
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = {"product": "JARVIS-Windows", "v": 1}


def load_key(path: Path) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(path.read_text().strip()))


def initialize(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    keys = {}
    for name in ("activation", "updates"):
        path = directory / f"{name}.key"
        if not path.exists():
            private = Ed25519PrivateKey.generate()
            raw = private.private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
            with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as output:
                output.write(raw.hex() + "\n")
        keys[name] = load_key(path).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    config = ROOT / "app" / "core" / "public_keys.py"
    config.write_text(
        '"""Public verification keys for this distribution."""\n'
        f'ACTIVATION_PUBLIC = "{keys["activation"]}"\nUPDATES_PUBLIC = "{keys["updates"]}"\n',
        encoding="utf-8")


def sign(key, content):
    payload = json.dumps(content, separators=(",", ":"), ensure_ascii=False)
    return {"payload": payload, "signature": base64.b64encode(key.sign(payload.encode("utf-8"))).decode()}


def issue(key, request_path, days):
    request = json.loads(request_path.read_bytes())
    fingerprint = request["hwid"]
    if request["product"] != PRODUCT["product"] or request["v"] != 1 or request["purpose"] != "request":
        raise ValueError("Неподдерживаемый запрос.")
    if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
        raise ValueError("Некорректный HWID.")
    now = int(time.time())
    return sign(key, PRODUCT | {"purpose": "license", "hwid": fingerprint,
                                "iat": now, "exp": now + days * 86400})


def manifest(key, installer, version):
    import re
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Версия должна иметь формат X.Y.Z.")
    name = f"JARVIS-Setup-{version}-x64.exe"
    if installer.name != name:
        raise ValueError(f"Ожидается имя установщика {name}.")
    with installer.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return sign(key, PRODUCT | {"purpose": "update", "version": version, "file": name,
                                "sha256": digest, "size": installer.stat().st_size})


def main():
    parser = argparse.ArgumentParser(description="Издатель JARVIS Windows")
    parser.add_argument("--keys", required=True, type=Path)
    methods = parser.add_subparsers(dest="command", required=True)
    methods.add_parser("init")
    activation = methods.add_parser("issue")
    activation.add_argument("request", type=Path)
    activation.add_argument("output", type=Path)
    activation.add_argument("--days", type=int, choices=range(1, 91), default=30)
    update = methods.add_parser("manifest")
    update.add_argument("installer", type=Path)
    update.add_argument("version")
    update.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "init":
        initialize(args.keys)
        return
    if args.command == "issue":
        data = issue(load_key(args.keys / "activation.key"), args.request, args.days)
    else:
        data = manifest(load_key(args.keys / "updates.key"), args.installer, args.version)
    args.output.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
