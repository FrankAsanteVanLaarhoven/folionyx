"""Folionyx sign-in: local user accounts, passwords (PBKDF2-HMAC-SHA256), authenticator-app two-factor sign-in
(TOTP, RFC 6238), one-time recovery codes, sessions and the MFA policy for filing roles. Standard library only.

Storage: <private>/users.json (mode 0600; never synced to the store, never zipped). TOTP secrets are sealed with
vault.py; passwords and recovery codes are stored only as salted hashes. Nothing secret is ever logged; the auth
audit log (<private>/auth-audit.jsonl) records events, usernames and timestamps only.

Accounts are optional: until the first account is created Folionyx behaves as before (single local user, no
sign-in, Gov-Client-Multi-Factor empty). Once an account exists every API call needs a signed-in session.
"""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from . import totp, vault, qr

ROLES = ("admin", "preparer", "approver", "submitter")
FILING_ROLES = ("approver", "submitter")      # approve or submit HMRC / Companies House filings
MAX_FAILURES = 5                               # per user, within FAILURE_WINDOW
FAILURE_WINDOW = 15 * 60
LOCKOUT = 15 * 60
CHALLENGE_TTL = 5 * 60
SESSION_IDLE = 60 * 60
SESSION_MAX = 12 * 60 * 60
ENROL_TTL = 15 * 60
RECOVERY_CODES = 10
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._@-]{1,63}$")


class AuthError(RuntimeError):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def _utc(ts=None):
    return datetime.datetime.fromtimestamp(time.time() if ts is None else ts, datetime.timezone.utc)


def _iso(ts=None):
    return _utc(ts).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (_utc(ts).microsecond // 1000)


class AuthStore:
    PBKDF2_ITERATIONS = 600_000

    def __init__(self, private_dir):
        self.dir = private_dir
        self.path = os.path.join(private_dir, "users.json")
        self._lock = threading.RLock()
        self._sessions = {}     # token -> session dict (memory only)
        self._challenges = {}   # token -> {username, created}

    # ---------------------------------------------------------------- storage
    def _load(self):
        if not os.path.exists(self.path):
            return {"version": 1, "salt": None, "policy": {"mfa_required_for_filing_roles": True}, "users": {}}
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data):
        if not data.get("salt"):
            data["salt"] = secrets.token_hex(16)
        vault._write_private(self.path, json.dumps(data, indent=1, sort_keys=True).encode("utf-8"))

    def _audit(self, event, username=None, **extra):
        rec = dict(extra, at=_iso(), event=event, user=username)
        os.makedirs(self.dir, exist_ok=True)
        p = os.path.join(self.dir, "auth-audit.jsonl")
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    def _mk(self):
        return vault.master_key(self.dir)

    # ---------------------------------------------------------------- helpers
    def enabled(self):
        with self._lock:
            return bool(self._load()["users"])

    def policy(self):
        with self._lock:
            return dict(self._load()["policy"])

    def _pw_hash(self, password, salt=None, iterations=None):
        salt = salt or secrets.token_hex(16)
        it = iterations or self.PBKDF2_ITERATIONS
        h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), it).hex()
        return {"alg": "pbkdf2_sha256", "iterations": it, "salt": salt, "hash": h}

    def _pw_ok(self, user, password):
        pw = user.get("pw") or {}
        if not pw:
            return False
        cand = self._pw_hash(password or "", pw["salt"], pw["iterations"])["hash"]
        return hmac.compare_digest(cand, pw["hash"])

    @staticmethod
    def _check_password_strength(pw):
        if len(pw or "") < 12:
            raise AuthError("Use a password of at least 12 characters.")

    def _locked(self, user, now):
        f = user.get("failures") or {}
        return f.get("locked_until") and f["locked_until"] > now

    def _fail(self, data, username, now, what):
        u = data["users"][username]
        f = u.get("failures") or {"count": 0, "first": now}
        if now - f.get("first", now) > FAILURE_WINDOW:
            f = {"count": 0, "first": now}
        f["count"] += 1
        if f["count"] >= MAX_FAILURES:
            f["locked_until"] = now + LOCKOUT
            f["count"], f["first"] = 0, now
            self._audit("locked_out", username, reason=what)
        u["failures"] = f
        self._save(data)
        self._audit("failed_" + what, username)

    def _reset_failures(self, data, username):
        data["users"][username].pop("failures", None)

    def unique_reference(self, data, user):
        """HMRC Gov-Client-Multi-Factor unique-reference: salted SHA-256 of the factor's random ID (never the secret)."""
        return hashlib.sha256((data["salt"] + ":" + user["mfa"]["factor_id"]).encode()).hexdigest()

    def public_user(self, user):
        m = user.get("mfa") or {}
        return {"username": user["username"], "display_name": user["display_name"], "roles": list(user["roles"]),
                "mfa_enabled": bool(m.get("enabled")), "mfa_enrolled_at": m.get("enrolled_at"),
                "recovery_codes_left": len((user.get("recovery") or {}).get("hashes") or []) if m.get("enabled") else 0,
                "created": user.get("created")}

    def mfa_required_for(self, data, user):
        return bool(data["policy"].get("mfa_required_for_filing_roles", True)) and any(r in FILING_ROLES for r in user["roles"])

    # ---------------------------------------------------------------- users
    def create_user(self, username, display_name, password, roles, actor=None):
        with self._lock:
            data = self._load()
            first = not data["users"]
            if not first and not actor:
                raise AuthError("Only an admin can add users.", 403)
            if not first:
                a = data["users"].get(actor)
                if not a or "admin" not in a["roles"]:
                    raise AuthError("Only an admin can add users.", 403)
            username = (username or "").strip().lower()
            if not USERNAME_RE.match(username):
                raise AuthError("Username: 2-64 characters, letters, digits, . _ @ -")
            if username in data["users"]:
                raise AuthError("That username already exists.", 409)
            display_name = (display_name or "").strip()
            if len(display_name) < 3:
                raise AuthError("Enter the person's full name (recorded in audit trails).")
            self._check_password_strength(password)
            roles = sorted(set(ROLES) if first else set(roles or ["preparer"]))
            if any(r not in ROLES for r in roles):
                raise AuthError("Unknown role")
            data["users"][username] = {"username": username, "display_name": display_name, "roles": roles,
                                       "pw": self._pw_hash(password), "created": _iso(), "mfa": {"enabled": False}}
            self._save(data)
            self._audit("user_created", username, by=actor or "first-run set-up", roles=roles)
            return self.public_user(data["users"][username])

    def set_roles(self, actor, username, roles):
        with self._lock:
            data = self._load()
            self._require_admin(data, actor)
            if username not in data["users"]:
                raise AuthError("No such user", 404)
            roles = sorted(set(roles or []))
            if any(r not in ROLES for r in roles):
                raise AuthError("Unknown role")
            if username == actor and "admin" not in roles:
                raise AuthError("You cannot remove your own admin role.")
            data["users"][username]["roles"] = roles
            self._save(data)
            self._audit("roles_changed", username, by=actor, roles=roles)
            return self.public_user(data["users"][username])

    def list_users(self, actor):
        with self._lock:
            data = self._load()
            self._require_admin(data, actor)
            return [self.public_user(u) for u in data["users"].values()]

    def set_policy(self, actor, mfa_required_for_filing_roles):
        with self._lock:
            data = self._load()
            self._require_admin(data, actor)
            data["policy"]["mfa_required_for_filing_roles"] = bool(mfa_required_for_filing_roles)
            self._save(data)
            self._audit("policy_changed", actor, mfa_required_for_filing_roles=bool(mfa_required_for_filing_roles))
            return dict(data["policy"])

    def change_password(self, username, old, new):
        with self._lock:
            data = self._load()
            u = data["users"].get(username)
            if not u or not self._pw_ok(u, old):
                raise AuthError("Current password is wrong.", 403)
            self._check_password_strength(new)
            u["pw"] = self._pw_hash(new)
            self._save(data)
            self._audit("password_changed", username)

    def admin_reset_mfa(self, actor, username):
        with self._lock:
            data = self._load()
            self._require_admin(data, actor)
            u = data["users"].get(username)
            if not u:
                raise AuthError("No such user", 404)
            u["mfa"] = {"enabled": False}
            u.pop("recovery", None)
            self._save(data)
            self._drop_sessions(username)
            self._audit("mfa_reset_by_admin", username, by=actor)
            return self.public_user(u)

    def _require_admin(self, data, actor):
        a = data["users"].get(actor or "")
        if not a or "admin" not in a["roles"]:
            raise AuthError("Admins only.", 403)

    # ---------------------------------------------------------------- sign-in
    def login(self, username, password, now=None):
        now = time.time() if now is None else now
        username = (username or "").strip().lower()
        with self._lock:
            data = self._load()
            u = data["users"].get(username)
            if not u:
                self._pw_hash(password or "")   # same work either way
                raise AuthError("Wrong username or password.", 401)
            if self._locked(u, now):
                raise AuthError("Too many failed attempts. Try again in 15 minutes.", 429)
            if not self._pw_ok(u, password):
                self._fail(data, username, now, "password")
                raise AuthError("Wrong username or password.", 401)
            if (u.get("mfa") or {}).get("enabled"):
                tok = secrets.token_urlsafe(32)
                self._challenges[tok] = {"username": username, "created": now}
                return {"mfa_required": True, "challenge": tok}
            self._reset_failures(data, username)
            self._save(data)
            self._audit("signed_in", username, mfa=False)
            return {"mfa_required": False, "session": self._new_session(username, None, now),
                    "enrolment_required": self.mfa_required_for(data, u)}

    def verify_mfa(self, challenge, code=None, now=None, recovery_code=None):
        now = time.time() if now is None else now
        with self._lock:
            ch = self._challenges.get(challenge or "")
            if not ch or now - ch["created"] > CHALLENGE_TTL:
                self._challenges.pop(challenge or "", None)
                raise AuthError("Sign-in expired. Enter your password again.", 401)
            username = ch["username"]
            data = self._load()
            u = data["users"][username]
            if self._locked(u, now):
                self._challenges.pop(challenge, None)
                raise AuthError("Too many failed attempts. Try again in 15 minutes.", 429)
            m = u["mfa"]
            if recovery_code:
                if not self._use_recovery(u, recovery_code):
                    self._fail(data, username, now, "recovery_code")
                    raise AuthError("That recovery code is not valid (each code works once).", 401)
                factor = {"type": "OTHER", "timestamp": _iso(now),
                          "unique_reference": hashlib.sha256((data["salt"] + ":recovery:" + m["factor_id"]).encode()).hexdigest()}
                event = "signed_in_recovery_code"
            else:
                secret = vault.open_(self._mk(), m["secret"])
                step = totp.verify(secret, code, now, drift=1, last_step=m.get("last_step"))
                if step is None:
                    self._fail(data, username, now, "totp")
                    raise AuthError("That code is not valid. Codes change every 30 seconds and each one works once.", 401)
                m["last_step"] = step
                factor = {"type": "TOTP", "timestamp": _iso(now), "unique_reference": self.unique_reference(data, u)}
                event = "signed_in"
            m["last_success"] = factor["timestamp"]
            self._reset_failures(data, username)
            self._save(data)
            self._challenges.pop(challenge, None)
            self._audit(event, username, mfa=factor["type"])
            left = len((u.get("recovery") or {}).get("hashes") or [])
            return {"session": self._new_session(username, factor, now), "recovery_codes_left": left}

    def _new_session(self, username, factor, now):
        tok = secrets.token_urlsafe(32)
        self._sessions[tok] = {"username": username, "created": now, "last": now, "mfa": factor}
        return tok

    def session(self, token, now=None):
        now = time.time() if now is None else now
        with self._lock:
            s = self._sessions.get(token or "")
            if not s:
                return None
            if now - s["last"] > SESSION_IDLE or now - s["created"] > SESSION_MAX:
                self._sessions.pop(token, None)
                return None
            data = self._load()
            u = data["users"].get(s["username"])
            if not u:
                self._sessions.pop(token, None)
                return None
            s["last"] = now
            return {"token": token, "user": self.public_user(u), "mfa": dict(s["mfa"]) if s["mfa"] else None,
                    "mfa_required": self.mfa_required_for(data, u)}

    def logout(self, token):
        with self._lock:
            s = self._sessions.pop(token or "", None)
            if s:
                self._audit("signed_out", s["username"])

    def _drop_sessions(self, username):
        for t in [t for t, s in self._sessions.items() if s["username"] == username]:
            self._sessions.pop(t, None)

    # ---------------------------------------------------------------- enrolment
    def begin_enrolment(self, token, now=None):
        now = time.time() if now is None else now
        s = self.session(token, now)
        if not s:
            raise AuthError("Sign in first.", 401)
        with self._lock:
            data = self._load()
            u = data["users"][s["user"]["username"]]
            if u["mfa"].get("enabled"):
                raise AuthError("Two-factor sign-in is already on. Turn it off first to enrol a new authenticator.")
            secret = totp.new_secret()
            u["mfa"]["pending"] = vault.seal(self._mk(), secret)
            u["mfa"]["pending_created"] = now
            self._save(data)
            self._audit("mfa_enrolment_started", u["username"])
            uri = totp.otpauth_uri(secret, u["username"])
            key = totp.b32(secret)
            return {"otpauth_uri": uri, "qr_svg": qr.svg(uri, 5), "manual_key": " ".join(key[i:i + 4] for i in range(0, len(key), 4)),
                    "issuer": "Folionyx", "account": u["username"], "algorithm": "SHA1", "digits": totp.DIGITS, "period": totp.STEP}

    def confirm_enrolment(self, token, code, now=None):
        now = time.time() if now is None else now
        s = self.session(token, now)
        if not s:
            raise AuthError("Sign in first.", 401)
        with self._lock:
            data = self._load()
            username = s["user"]["username"]
            u = data["users"][username]
            m = u["mfa"]
            if self._locked(u, now):
                raise AuthError("Too many failed attempts. Try again in 15 minutes.", 429)
            if not m.get("pending") or now - m.get("pending_created", 0) > ENROL_TTL:
                raise AuthError("Start the set-up again (the QR code is valid for 15 minutes).")
            secret = vault.open_(self._mk(), m["pending"])
            step = totp.verify(secret, code, now, drift=1)
            if step is None:
                self._fail(data, username, now, "enrol_code")
                raise AuthError("That code does not match. Check the time on your phone and try the current code.", 400)
            codes = self._new_recovery(data, u)
            u["mfa"] = {"enabled": True, "secret": m["pending"], "factor_id": secrets.token_hex(16), "enrolled_at": _iso(now),
                        "last_step": step, "last_success": _iso(now)}
            self._reset_failures(data, username)
            self._save(data)
            # the code just entered proves the factor: this session now counts as MFA-verified
            factor = {"type": "TOTP", "timestamp": _iso(now), "unique_reference": self.unique_reference(data, u)}
            self._sessions[token]["mfa"] = factor
            self._audit("mfa_enabled", username)
            return {"enabled": True, "recovery_codes": codes}

    def disable_mfa(self, token, code, now=None):
        now = time.time() if now is None else now
        s = self.session(token, now)
        if not s:
            raise AuthError("Sign in first.", 401)
        with self._lock:
            data = self._load()
            username = s["user"]["username"]
            u = data["users"][username]
            if not u["mfa"].get("enabled"):
                raise AuthError("Two-factor sign-in is not on.")
            if self.mfa_required_for(data, u):
                raise AuthError("Your roles (approve / submit filings) require two-factor sign-in. An admin can change the policy or your roles.", 403)
            self._check_code(data, u, code, now)
            u["mfa"] = {"enabled": False}
            u.pop("recovery", None)
            self._save(data)
            self._sessions[token]["mfa"] = None
            self._audit("mfa_disabled", username)
            return {"enabled": False}

    def regenerate_recovery(self, token, code, now=None):
        now = time.time() if now is None else now
        s = self.session(token, now)
        if not s:
            raise AuthError("Sign in first.", 401)
        with self._lock:
            data = self._load()
            u = data["users"][s["user"]["username"]]
            if not u["mfa"].get("enabled"):
                raise AuthError("Turn on two-factor sign-in first.")
            self._check_code(data, u, code, now)
            codes = self._new_recovery(data, u)
            self._save(data)
            self._audit("recovery_codes_regenerated", u["username"])
            return {"recovery_codes": codes}

    def _check_code(self, data, u, code, now):
        if self._locked(u, now):
            raise AuthError("Too many failed attempts. Try again in 15 minutes.", 429)
        step = totp.verify(vault.open_(self._mk(), u["mfa"]["secret"]), code, now, drift=1, last_step=u["mfa"].get("last_step"))
        if step is None:
            self._fail(data, u["username"], now, "totp")
            raise AuthError("That code is not valid.", 401)
        u["mfa"]["last_step"] = step

    # ---------------------------------------------------------------- recovery codes
    @staticmethod
    def _norm_code(c):
        return re.sub(r"[^a-z0-9]", "", str(c or "").lower())

    def _rc_hash(self, salt, code):
        return hashlib.pbkdf2_hmac("sha256", self._norm_code(code).encode(), bytes.fromhex(salt), 10_000).hex()

    def _new_recovery(self, data, u):
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
        codes = ["".join(secrets.choice(alphabet) for _ in range(10)) for _ in range(RECOVERY_CODES)]
        codes = [c[:5] + "-" + c[5:] for c in codes]
        salt = secrets.token_hex(16)
        u["recovery"] = {"salt": salt, "hashes": [self._rc_hash(salt, c) for c in codes], "created": _iso()}
        return codes

    def _use_recovery(self, u, code):
        r = u.get("recovery") or {}
        h = self._rc_hash(r.get("salt") or "00", code)
        for i, x in enumerate(r.get("hashes") or []):
            if hmac.compare_digest(h, x):
                r["hashes"].pop(i)
                return True
        return False
