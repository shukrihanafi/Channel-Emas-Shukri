"""Sulit dengan kunci awam, buka hanya di GitHub Actions (kunci peribadi diterbitkan daripada rahsia EMB_KEY)."""
import os
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RAW = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _kdf(bahan, info):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(bahan)


def _peribadi():
    k = os.environ["EMB_KEY"]
    if len(k) < 8: raise RuntimeError("EMB_KEY tiada")
    return X25519PrivateKey.from_private_bytes(_kdf(k.encode(), b"fail-awam-v1"))


def awam():
    return _peribadi().public_key().public_bytes(*RAW).hex()


def sulit(data, awam_hex):
    e = X25519PrivateKey.generate(); n = os.urandom(12)
    k = _kdf(e.exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(awam_hex))), b"fail-v1")
    return e.public_key().public_bytes(*RAW) + n + AESGCM(k).encrypt(n, data, None)


def buka(blob):
    k = _kdf(_peribadi().exchange(X25519PublicKey.from_public_bytes(blob[:32])), b"fail-v1")
    return AESGCM(k).decrypt(blob[32:44], blob[44:], None)
