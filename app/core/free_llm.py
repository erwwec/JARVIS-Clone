# -*- coding: utf-8 -*-
"""Local Free-LLM Router client and per-user router credential."""
from __future__ import annotations
from urllib.parse import urlsplit
import requests

DEFAULT_URL = 'http://127.0.0.1:4000/v1'
DEFAULT_MODEL = 'auto'

class RouterError(Exception):
    pass

def save_key(settings, key: str) -> None:
    settings.set("free_llm_api_key", key.strip())


def load_key(settings) -> str:
    return str(settings.get("free_llm_api_key", "") or "")


def local_url(value: str) -> str:
    base = (value or DEFAULT_URL).strip().rstrip('/')
    try:
        p = urlsplit(base)
        port = p.port
    except ValueError as exc:
        raise RouterError('Некорректный адрес Free-LLM Router.') from exc
    if (p.scheme != 'http' or p.hostname not in ('127.0.0.1', 'localhost', '::1')
        or p.username is not None or p.password is not None or p.query or p.fragment or p.path != '/v1'):
        raise RouterError('Для безопасности укажите локальный адрес http://127.0.0.1:4000/v1.')
    return base

def _request(method: str, base: str, key: str, path: str, payload=None):
    if not key.strip():
        raise RouterError('Введите ключ роутера fllm-… в настройках нейросети.')
    url = local_url(base) + path
    try:
        with requests.Session() as session:
            session.trust_env = False
            r = session.request(method, url, headers={'Authorization': 'Bearer ' + key}, json=payload,
                                timeout=(5, 90 if method == 'POST' else 8), allow_redirects=False)
        if r.status_code in (401, 403):
            raise RouterError('Роутер отклонил ключ. Проверьте ключ fllm-… в его панели.')
        if r.status_code == 429:
            raise RouterError('Достигнут лимит. Проверьте провайдеров и квоты в панели роутера.')
        if not 200 <= r.status_code < 300:
            raise RouterError(f'Роутер вернул ошибку HTTP {r.status_code}. Проверьте его панель и доступность моделей.')
        return r.json()
    except requests.Timeout as exc:
        raise RouterError('Роутер не ответил вовремя. Проверьте его и доступность моделей.') from exc
    except requests.ConnectionError as exc:
        raise RouterError('Не удалось подключиться к роутеру. Запустите Free-LLM Router и проверьте адрес.') from exc
    except (requests.RequestException, ValueError) as exc:
        raise RouterError('Роутер вернул некорректный ответ. Проверьте его панель.') from exc

def check(base: str, key: str) -> None:
    result = _request('GET', base, key, '/models')
    if not isinstance(result, dict) or not isinstance(result.get('data'), list):
        raise RouterError('Неожиданный ответ /v1/models: убедитесь, что это Free-LLM Router.')

def chat(base: str, key: str, model: str, messages: list[dict]) -> str:
    result = _request('POST', base, key, '/chat/completions', {'model': model.strip() or DEFAULT_MODEL, 'messages': messages, 'stream': False})
    try:
        text = result['choices'][0]['message']['content']
        if not isinstance(text, str) or not text.strip():
            raise ValueError('empty response')
        return text.strip()
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RouterError('Роутер не вернул текст ответа. Проверьте доступность моделей.') from exc
