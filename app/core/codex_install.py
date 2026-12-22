"""Use the installed Codex CLI for login and read-only chat."""
from __future__ import annotations

import json
import os
import queue
import threading
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def _command() -> list[str]:
    native = shutil.which("codex.exe")
    if native:
        return [native]
    shim, node = shutil.which("codex.cmd"), shutil.which("node.exe")
    if shim and node:
        script = Path(shim).parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        if script.is_file():
            return [node, str(script)]
    raise OSError("Codex CLI не найден. Установите его и добавьте codex в PATH.")


def available() -> bool:
    try:
        _command()
        return True
    except OSError:
        return False


def _status(exe: list[str]) -> bool:
    return subprocess.run([*exe, "login", "status"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=20).returncode == 0


def _kill_group(process: subprocess.Popen) -> None:
    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    try:
        subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=6)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if process.poll() is None:
        process.kill()
    process.wait()


def _replies(process, deadline):
    """Read stdio on a worker because Windows cannot select on pipe handles."""
    messages = queue.Queue()

    def read():
        for line in process.stdout:
            messages.put(line)
        messages.put(None)

    threading.Thread(target=read, daemon=True).start()
    while time.monotonic() < deadline:
        try:
            line = messages.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            break
        if line is None:
            break
        if line.strip():
            yield json.loads(line)


def list_models(timeout: int = 15) -> list[dict]:
    """Discover the installed CLI's models and reasoning options."""
    exe = _command()
    with subprocess.Popen([*exe, "app-server", "--listen", "stdio://"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW) as process:
        deadline = time.monotonic() + timeout
        replies = _replies(process, deadline)

        def send(method, params, message_id=None):
            request = {"method": method, "params": params}
            if message_id is not None:
                request["id"] = message_id
            process.stdin.write(json.dumps(request).encode("utf-8") + b"\n")
            process.stdin.flush()

        def result(message_id):
            for reply in replies:
                if reply.get("id") == message_id and "method" not in reply:
                    if "result" not in reply:
                        raise OSError("Codex отклонил запрос списка моделей.")
                    return reply["result"]
            raise OSError("Codex не вернул список моделей вовремя.")

        try:
            send("initialize", {"clientInfo": {"name": "jarvis", "title": "JARVIS", "version": "1.0.0"}}, 1)
            result(1)
            send("initialized", {})
            models, cursor, seen = [], None, set()
            for message_id in range(2, 22):
                params = {"limit": 50, "includeHidden": False}
                if cursor is not None:
                    params["cursor"] = cursor
                send("model/list", params, message_id)
                page = result(message_id)
                models.extend(model for model in page["data"]
                              if not model.get("hidden") and isinstance(model.get("model"), str)
                              and "text" in model.get("inputModalities", ["text"]))
                cursor = page.get("nextCursor")
                if not cursor or cursor in seen:
                    return models
                seen.add(cursor)
            return models
        except (ValueError, AttributeError, TypeError, KeyError, OSError):
            raise OSError("Не удалось загрузить модели Codex. Проверьте CLI и нажмите «Обновить».") from None
        finally:
            replies.close()
            if process.poll() is None:
                _kill_group(process)


def chat(prompt: str, model: str = "", timeout: int = 180, cancelled=None, *,
         web_search: bool = False, effort: str = "auto") -> str:
    exe = _command()
    with tempfile.TemporaryDirectory(prefix="jarvis-codex-") as directory, tempfile.TemporaryFile() as source:
        out = Path(directory) / "answer.txt"
        args = [*exe, "-a", "never", "exec", "--skip-git-repo-check", "--ephemeral",
                "--sandbox", "read-only", "--color", "never", "-o", str(out)]
        mode = "live" if web_search else "disabled"
        args += ["-c", f'web_search="{mode}"']
        if effort and effort != "auto":
            args += ["-c", "model_reasoning_effort=" + json.dumps(effort)]
        if model.strip():
            args += ["-m", model.strip()]
        if cancelled is not None and cancelled.is_set():
            raise OSError("Запрос отменён.")
        source.write(prompt.encode("utf-8"))
        source.seek(0)
        with subprocess.Popen([*args, "-"], cwd=directory, stdin=source,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as process:
            deadline = time.monotonic() + timeout
            try:
                while process.poll() is None:
                    if cancelled is not None and cancelled.wait(0.05):
                        raise OSError("Запрос отменён.")
                    if cancelled is None:
                        time.sleep(0.05)
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired("codex exec", timeout)
            finally:
                if process.poll() is None:
                    _kill_group(process)
            answer = out.read_text(encoding="utf-8", errors="replace").strip() if out.exists() else ""
        if process.returncode or not answer:
            raise OSError("Codex не вернул ответ. Проверьте вход, доступность модели и подключение к интернету.")
    return answer


def connect(progress, model: str = "", *, effort: str = "auto", web_search: bool = False) -> tuple[str, str]:
    if not available():
        return "missing", "Установите Codex CLI для Linux и добавьте codex в PATH."
    try:
        exe = _command()
        progress("Проверяю вход в аккаунт…")
        if not _status(exe):
            progress("Открываю браузер: войдите в аккаунт ChatGPT и подтвердите доступ для Codex.")
            try:
                subprocess.run([*exe, "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=600)
            except subprocess.TimeoutExpired:
                return "error", "Вход не подтверждён за 10 минут. Нажмите кнопку ещё раз."
            if not _status(exe):
                return "error", "Вход не завершён. Проверьте браузер по умолчанию и повторите подключение."
        progress("Проверяю ответ Codex…")
        try:
            chat("Ответь одним словом: готов.", model, timeout=120, effort=effort, web_search=web_search)
        except (OSError, subprocess.TimeoutExpired):
            return "error", ("Вход выполнен, но Codex не ответил. Проверьте сеть и доступ к модели. "
                             "Попробуйте модель по умолчанию и уровень рассуждения «Авто».")
        return "connected", "Codex подключён. Ответы в чате идут через ваш аккаунт ChatGPT."
    except (OSError, subprocess.TimeoutExpired):
        return "error", "Не удалось проверить вход в Codex CLI. Проверьте установку и подключение."
