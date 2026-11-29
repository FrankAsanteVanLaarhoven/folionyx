"""TOTP (RFC 6238) on HOTP (RFC 4226), standard library only. Default profile matches authenticator apps:
SHA-1, 6 digits, 30-second steps, Base32 secret (RFC 4648, no padding in the otpauth URI)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

DIGESTS = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}
STEP = 30
DIGITS = 6


def new_secret(nbytes=20):
    """160-bit random secret (RFC 4226 recommends at least 128 bits, 160 preferred)."""
    return secrets.token_bytes(nbytes)


def b32(secret):
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def from_b32(text):
    t = "".join(text.split()).upper()
    return base64.b32decode(t + "=" * (-len(t) % 8))


def hotp(secret, counter, digits=DIGITS, algorithm="SHA1"):
    mac = hmac.new(secret, struct.pack(">Q", counter), DIGESTS[algorithm]).digest()
    off = mac[-1] & 0x0F
    code = struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF
    return str(code % (10 ** digits)).zfill(digits)


def step_at(t=None, step=STEP):
    return int((time.time() if t is None else t) // step)


def totp(secret, t=None, digits=DIGITS, algorithm="SHA1", step=STEP):
    return hotp(secret, step_at(t, step), digits, algorithm)


def verify(secret, code, t=None, drift=1, last_step=None, digits=DIGITS, algorithm="SHA1", step=STEP):
    """Return the matching time step (int) or None. Accepts ±drift steps; rejects any step <= last_step (no reuse)."""
    code = "".join(str(code or "").split())
    if len(code) != digits or not code.isdigit():
        return None
    now = step_at(t, step)
    for s in range(now - drift, now + drift + 1):
        if last_step is not None and s <= last_step:
            continue
        if hmac.compare_digest(hotp(secret, s, digits, algorithm), code):
            return s
    return None


def otpauth_uri(secret, account, issuer="Folionyx"):
    label = quote(issuer, safe="") + ":" + quote(account, safe="@.")
    return "otpauth://totp/%s?%s" % (label, urlencode({"secret": b32(secret), "issuer": issuer, "algorithm": "SHA1",
                                                       "digits": DIGITS, "period": STEP}))
