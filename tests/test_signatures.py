import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core.activation import verify, request_data
from core.signatures import SignatureError
from core.updater import validate_manifest, verify_installer
from publisher.keys import manifest, sign

PRODUCT = {"product": "JARVIS-Windows", "v": 1}


class Signatures(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.public = self.private.public_key().public_bytes_raw().hex()

    def test_activation_binding_and_expiry(self):
        signed = sign(self.private, PRODUCT | {"purpose": "license", "hwid": "a" * 64, "iat": 10, "exp": 50})
        raw = json.dumps(signed).encode()
        self.assertEqual(verify(raw, "a" * 64, public_key=self.public, now=20)["exp"], 50)
        with self.assertRaises(SignatureError):
            verify(raw, "b" * 64, public_key=self.public, now=20)
        with self.assertRaises(SignatureError):
            verify(raw, "a" * 64, public_key=self.public, now=50)
        changed = dict(signed, payload=signed["payload"].replace('"exp":50', '"exp":90'))
        with self.assertRaises(SignatureError):
            verify(json.dumps(changed).encode(), "a" * 64, public_key=self.public, now=60)
        self.assertNotIn("host", request_data("a" * 64))

    def test_update_verification(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "JARVIS-Setup-0.5.1-x64.exe"
            file.write_bytes(b"setup")
            raw = json.dumps(manifest(self.private, file, "0.5.1")).encode()
            metadata = validate_manifest(raw, self.public)
            verify_installer(file, metadata)
            file.write_bytes(b"other")
            with self.assertRaises(ValueError):
                verify_installer(file, metadata)
            with self.assertRaises(SignatureError):
                validate_manifest(raw, Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex())
