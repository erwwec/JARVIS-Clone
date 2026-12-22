"""Prepare the standalone Windows payload from pinned runtime and model assets."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON_VER = "3.13.11"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON_VER}/python-{PYTHON_VER}-embed-amd64.zip"
PYTHON_SHA = "1ec066fb61ba5e8c73e29e048cd07c26850f74585e3a116005135b31b8004890"


def verify(path, expected):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Контрольная сумма не совпала: {path.name}")


def download(url, path, expected):
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as response, path.open("wb") as out:
            shutil.copyfileobj(response, out)
    verify(path, expected)


def stage(arguments):
    build = arguments.build.resolve()
    payload = build / "payload"
    python = payload / "python"
    app = payload / "app"
    cache = build / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / "python-win.zip"
    download(PYTHON_URL, archive, PYTHON_SHA)
    python.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(python)
    (python / "python313._pth").write_text(
        "python313.zip\n.\nLib\\site-packages\n..\\app\nimport site\n", encoding="ascii")
    packages = python / "Lib" / "site-packages"
    if not arguments.preinstalled:
        subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:",
                        "--target", str(packages), "-r", str(ROOT / "packaging/requirements-windows.txt")],
                       check=True)
    if not (packages / "PySide6").is_dir():
        raise ValueError("Отсутствуют зависимости для Windows.")
    shutil.copytree(ROOT / "app", app, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.onnx", "v3_vocab.txt"))
    lock = json.loads((ROOT / "packaging" / "model-lock.json").read_text())
    models = app / "runtime" / "gigaam"
    for name, sha in lock["models"].items():
        if arguments.models:
            model = arguments.models / name
            verify(model, sha)
        else:
            model = cache / name
            download(lock["base"] + name, model, sha)
        shutil.copyfile(model, models / name)
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, default=ROOT / "build")
    parser.add_argument("--models", type=Path)
    parser.add_argument("--preinstalled", action="store_true")
    args = parser.parse_args()
    print(stage(args))


if __name__ == "__main__":
    main()
