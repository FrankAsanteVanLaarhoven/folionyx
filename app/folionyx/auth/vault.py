"""At-rest protection for TOTP secrets, standard library only.

Python's standard library has no AES, so secrets are sealed with an authenticated stream construction built from
HMAC-SHA256: keystream = HMAC(k_enc, nonce || counter) blocks (CTR mode), then encrypt-then-MAC with
HMAC(k_mac, version || nonce || ciphertext). Keys are derived from a 256-bit master key that comes from
FOLIONYX_AUTH_KEY (64 hex characters) if set, otherwise from a key file created on first use with mode 0600
in the private data folder (never synced, never zipped). This keeps secrets unreadable in the users file and in
backups of it; it cannot protect against someone who can read both the users file and the key file (use
FOLIONYX_AUTH_KEY from the OS keychain / a password manager for that).
"""
import base64
import hashlib
import hmac
import os
import secrets

VERSION = b"FX1"


class VaultError(RuntimeError):
    pass


def _write_private(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def master_key(private_dir):
    env = os.environ.get("FOLIONYX_AUTH_KEY")
    if env:
        try:
            k = bytes.fromhex(env.strip())
        except ValueError:
            raise VaultError("FOLIONYX_AUTH_KEY must be 64 hex characters")
        if len(k) != 32:
            raise VaultError("FOLIONYX_AUTH_KEY must be 64 hex characters (256 bits)")
        return k
    p = os.path.join(private_dir, "auth.key")
    if not os.path.exists(p):
        _write_private(p, secrets.token_bytes(32))
    with open(p, "rb") as f:
        k = f.read()
    if len(k) != 32:
        raise VaultError("auth.key is damaged")
    return k


def _keys(mk):
    return hmac.new(mk, b"folionyx-enc", hashlib.sha256).digest(), hmac.new(mk, b"folionyx-mac", hashlib.sha256).digest()


def _stream(k, nonce, n):
    out, c = b"", 0
    while len(out) < n:
        out += hmac.new(k, nonce + c.to_bytes(8, "big"), hashlib.sha256).digest()
        c += 1
    return out[:n]


def seal(mk, plaintext):
    ke, km = _keys(mk)
    nonce = secrets.token_bytes(16)
    ct = bytes(a ^ b for a, b in zip(plaintext, _stream(ke, nonce, len(plaintext))))
    tag = hmac.new(km, VERSION + nonce + ct, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(VERSION + nonce + ct + tag).decode("ascii")


def open_(mk, token):
    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    if raw[:3] != VERSION or len(raw) < 3 + 16 + 32:
        raise VaultError("unknown sealed format")
    nonce, ct, tag = raw[3:19], raw[19:-32], raw[-32:]
    ke, km = _keys(mk)
    if not hmac.compare_digest(tag, hmac.new(km, VERSION + nonce + ct, hashlib.sha256).digest()):
        raise VaultError("sealed secret failed its integrity check (wrong key or tampered file)")
    return bytes(a ^ b for a, b in zip(ct, _stream(ke, nonce, len(ct))))
