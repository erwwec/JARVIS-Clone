"""Signed envelopes for release manifests and device licenses."""
from __future__ import annotations

import base64
import json
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class SignatureError(ValueError):
    pass


def read_signed(raw: bytes, public_hex: str, purpose: str) -> dict:
    if len(raw) > 32768:
        raise SignatureError("Подписанный файл слишком большой.")
    try:
        envelope = json.loads(raw.decode("utf-8"))
        payload = envelope["payload"]
        signature = base64.b64decode(envelope["signature"], validate=True)
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
        key.verify(signature, payload.encode("utf-8"))
        content = json.loads(payload)
        if content["product"] != "JARVIS-Windows" or content["purpose"] != purpose or content["v"] != 1:
            raise ValueError
        return content
    except (ValueError, TypeError, KeyError, AttributeError, InvalidSignature):
        raise SignatureError("Файл повреждён или подписан другим издателем.") from None
