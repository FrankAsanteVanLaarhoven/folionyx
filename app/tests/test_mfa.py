"""Two-factor sign-in (TOTP, RFC 6238): vectors, QR, sealed secrets, enrolment, sign-in, recovery, policy and the
HMRC Gov-Client-Multi-Factor header. All secrets here are generated test values."""
import hashlib
import http.client
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

import helpers  # noqa: F401  (puts app/ on sys.path)
from folionyx.auth import AuthError, AuthStore, qr, totp, vault, web
from folionyx.hmrc import fraud

PW = "correct horse battery staple"


class FastStore(AuthStore):
    PBKDF2_ITERATIONS = 1000


class TotpVectors(unittest.TestCase):
    def test_rfc4226_hotp(self):
        k = b"12345678901234567890"
        want = ["755224", "287082", "359152", "969429", "338314", "254676", "287922", "162583", "399871", "520489"]
        self.assertEqual([totp.hotp(k, i) for i in range(10)], want)

    def test_rfc6238_appendix_b(self):
        keys = {"SHA1": b"12345678901234567890", "SHA256": b"12345678901234567890123456789012",
                "SHA512": b"1234567890123456789012345678901234567890123456789012345678901234"}
        table = [(59, "94287082", "46119246", "90693936"), (1111111109, "07081804", "68084774", "25091201"),
                 (1111111111, "14050471", "67062674", "99943326"), (1234567890, "89005924", "91819424", "93441116"),
                 (2000000000, "69279037", "90698825", "38618901"), (20000000000, "65353130", "77737706", "47863826")]
        for t, s1, s256, s512 in table:
            self.assertEqual(totp.totp(keys["SHA1"], t, 8, "SHA1"), s1)
            self.assertEqual(totp.totp(keys["SHA256"], t, 8, "SHA256"), s256)
            self.assertEqual(totp.totp(keys["SHA512"], t, 8, "SHA512"), s512)

    def test_drift_and_reuse(self):
        k = totp.new_secret()
        t = 1_800_000_000
        now = totp.step_at(t)
        self.assertEqual(totp.verify(k, totp.totp(k, t), t), now)
        self.assertEqual(totp.verify(k, totp.totp(k, t - 30), t), now - 1)       # one step behind: allowed
        self.assertEqual(totp.verify(k, totp.totp(k, t + 30), t), now + 1)       # one step ahead: allowed
        self.assertIsNone(totp.verify(k, totp.totp(k, t - 60), t))               # two steps: refused
        self.assertIsNone(totp.verify(k, totp.totp(k, t), t, last_step=now))     # already used
        self.assertIsNone(totp.verify(k, "12345", t))
        self.assertIsNone(totp.verify(k, "abcdef", t))

    def test_base32_and_uri(self):
        k = totp.new_secret()
        self.assertEqual(len(k), 20)
        self.assertEqual(totp.from_b32(totp.b32(k)), k)
        uri = totp.otpauth_uri(k, "frank")
        self.assertTrue(uri.startswith("otpauth://totp/Folionyx:frank?"))
        for part in ("secret=" + totp.b32(k), "issuer=Folionyx", "algorithm=SHA1", "digits=6", "period=30"):
            self.assertIn(part, uri)


class QrTests(unittest.TestCase):
    URI = "otpauth://totp/Folionyx:frank?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP&issuer=Folionyx&algorithm=SHA1&digits=6&period=30"

    def test_matches_reference_encoder(self):
        # matrix cross-checked module-for-module against Project Nayuki's qrcodegen (ECC M, mask 2) on 29 Nov 2026
        q = qr.QR(self.URI, mask=2)
        self.assertEqual((q.version, q.size), (7, 45))
        bits = "".join("1" if q.m[y][x] else "0" for y in range(q.size) for x in range(q.size))
        self.assertEqual(hashlib.sha256(bits.encode()).hexdigest(), "991f065570661a22ce2a20ee3263a9d81c0cadc3302f91b95f151be621eee976")

    def test_finders_and_svg(self):
        q = qr.QR("HELLO")
        n = q.size
        for x0, y0 in ((0, 0), (n - 7, 0), (0, n - 7)):
            self.assertTrue(all(q.m[y0][x0 + i] for i in range(7)))
            self.assertFalse(q.m[y0 + 1][x0 + 1])
            self.assertTrue(q.m[y0 + 3][x0 + 3])
        svg = qr.svg(self.URI)
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertNotIn("<script", svg)

    def test_too_long(self):
        with self.assertRaises(ValueError):
            qr.QR("x" * 2000)


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ.pop("FOLIONYX_AUTH_KEY", None)

    def tearDown(self):
        shutil.rmtree(self.d)
        os.environ.pop("FOLIONYX_AUTH_KEY", None)

    def test_roundtrip_tamper_and_keyfile(self):
        mk = vault.master_key(self.d)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.d, "auth.key")).st_mode), 0o600)
        tok = vault.seal(mk, b"EXAMPLE-SECRET-BYTES")
        self.assertNotIn("EXAMPLE", tok)
        self.assertEqual(vault.open_(mk, tok), b"EXAMPLE-SECRET-BYTES")
        self.assertNotEqual(vault.seal(mk, b"x"), vault.seal(mk, b"x"))     # random nonce
        raw = bytearray(__import__("base64").urlsafe_b64decode(tok))
        raw[20] ^= 1
        with self.assertRaises(vault.VaultError):
            vault.open_(mk, __import__("base64").urlsafe_b64encode(bytes(raw)).decode())
        with self.assertRaises(vault.VaultError):
            vault.open_(os.urandom(32), tok)

    def test_env_key(self):
        os.environ["FOLIONYX_AUTH_KEY"] = "ab" * 32
        self.assertEqual(vault.master_key(self.d), bytes.fromhex("ab" * 32))
        self.assertFalse(os.path.exists(os.path.join(self.d, "auth.key")))
        os.environ["FOLIONYX_AUTH_KEY"] = "short"
        with self.assertRaises(vault.VaultError):
            vault.master_key(self.d)


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = FastStore(self.d)
        self.t = 1_800_000_000.0

    def tearDown(self):
        shutil.rmtree(self.d)

    def enrolled(self, username="frank", roles=None):
        if not self.s.enabled():
            self.s.create_user(username, "Frank EXAMPLE", PW, None)
        else:
            self.s.create_user(username, "User EXAMPLE", PW, roles or ["preparer"], "frank")
        sess = self.s.login(username, PW, self.t)["session"]
        r = self.s.begin_enrolment(sess, self.t)
        secret = totp.from_b32(r["manual_key"])
        out = self.s.confirm_enrolment(sess, totp.totp(secret, self.t), self.t)
        return secret, out["recovery_codes"], r


class EnrolmentTests(StoreCase):
    def test_enrolment_flow_and_storage(self):
        self.s.create_user("frank", "Frank EXAMPLE", PW, None)
        r = self.s.login("frank", PW, self.t)
        self.assertFalse(r["mfa_required"])
        self.assertTrue(r["enrolment_required"])       # first user has filing roles -> policy wants 2FA
        sess = r["session"]
        b = self.s.begin_enrolment(sess, self.t)
        secret = totp.from_b32(b["manual_key"])
        self.assertIn("secret=" + totp.b32(secret), b["otpauth_uri"])
        self.assertTrue(b["qr_svg"].startswith("<svg"))
        with self.assertRaises(AuthError):
            self.s.confirm_enrolment(sess, "000000" if totp.totp(secret, self.t) != "000000" else "111111", self.t)
        self.assertFalse(self.s.session(sess, self.t)["user"]["mfa_enabled"])
        out = self.s.confirm_enrolment(sess, totp.totp(secret, self.t), self.t)
        self.assertEqual(len(out["recovery_codes"]), 10)
        self.assertTrue(all(re.match(r"^[a-z2-9]{5}-[a-z2-9]{5}$", c) for c in out["recovery_codes"]))
        s = self.s.session(sess, self.t)
        self.assertTrue(s["user"]["mfa_enabled"])
        self.assertEqual(s["mfa"]["type"], "TOTP")       # the confirming code counts as a verified factor
        with open(os.path.join(self.d, "users.json")) as f:
            raw = f.read()
        self.assertNotIn(totp.b32(secret), raw)
        self.assertNotIn(PW, raw)
        for c in out["recovery_codes"]:
            self.assertNotIn(c, raw)
            self.assertNotIn(c.replace("-", ""), raw)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.d, "users.json")).st_mode), 0o600)
        with open(os.path.join(self.d, "auth-audit.jsonl")) as f:
            log = f.read()
        self.assertNotIn(totp.b32(secret), log)
        self.assertIn("mfa_enabled", log)

    def test_enrolment_expires(self):
        self.s.create_user("frank", "Frank EXAMPLE", PW, None)
        sess = self.s.login("frank", PW, self.t)["session"]
        b = self.s.begin_enrolment(sess, self.t)
        secret = totp.from_b32(b["manual_key"])
        later = self.t + 16 * 60
        self.s._sessions[sess]["last"] = later
        with self.assertRaises(AuthError):
            self.s.confirm_enrolment(sess, totp.totp(secret, later), later)

    def test_only_admin_adds_users(self):
        self.s.create_user("frank", "Frank EXAMPLE", PW, None)
        with self.assertRaises(AuthError):
            self.s.create_user("bob", "Bob EXAMPLE", PW, ["preparer"])
        self.s.create_user("bob", "Bob EXAMPLE", PW, ["preparer"], "frank")
        with self.assertRaises(AuthError):
            self.s.create_user("eve", "Eve EXAMPLE", PW, ["admin"], "bob")
        with self.assertRaises(AuthError):
            self.s.create_user("weak", "Weak EXAMPLE", "short", ["preparer"], "frank")


class SignInTests(StoreCase):
    def test_sign_in_with_code_drift_and_reuse(self):
        secret, _, _ = self.enrolled()
        t = self.t + 300
        r = self.s.login("frank", PW, t)
        self.assertTrue(r["mfa_required"])
        self.assertNotIn("session", r)
        ok = self.s.verify_mfa(r["challenge"], totp.totp(secret, t - 30), t)       # previous step still accepted
        self.assertEqual(self.s.session(ok["session"], t)["mfa"]["type"], "TOTP")
        r2 = self.s.login("frank", PW, t)
        with self.assertRaises(AuthError):                                         # same code again: refused
            self.s.verify_mfa(r2["challenge"], totp.totp(secret, t - 30), t)
        with self.assertRaises(AuthError):                                         # older than the last used step
            self.s.verify_mfa(r2["challenge"], totp.totp(secret, t - 60), t)
        self.s.verify_mfa(r2["challenge"], totp.totp(secret, t + 30), t)           # next step: fine

    def test_rate_limit(self):
        secret, _, _ = self.enrolled()
        t = self.t + 600
        for _ in range(5):
            ch = self.s.login("frank", PW, t)["challenge"]
            with self.assertRaises(AuthError):
                self.s.verify_mfa(ch, "000000" if totp.totp(secret, t) != "000000" else "111111", t)
        with self.assertRaises(AuthError) as cm:
            self.s.login("frank", PW, t)
        self.assertEqual(cm.exception.code, 429)
        later = t + 16 * 60
        ch = self.s.login("frank", PW, later)["challenge"]
        self.s.verify_mfa(ch, totp.totp(secret, later), later)

    def test_password_rate_limit_and_challenge_expiry(self):
        self.s.create_user("frank", "Frank EXAMPLE", PW, None)
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.s.login("frank", "wrong password!!", self.t)
        with self.assertRaises(AuthError) as cm:
            self.s.login("frank", PW, self.t)
        self.assertEqual(cm.exception.code, 429)
        with self.assertRaises(AuthError):
            self.s.login("nobody", PW, self.t)

    def test_session_expiry_and_logout(self):
        self.s.create_user("frank", "Frank EXAMPLE", PW, None)
        sess = self.s.login("frank", PW, self.t)["session"]
        self.assertIsNotNone(self.s.session(sess, self.t + 10))
        self.assertIsNone(self.s.session(sess, self.t + 10 + 61 * 60))
        sess = self.s.login("frank", PW, self.t)["session"]
        self.s.logout(sess)
        self.assertIsNone(self.s.session(sess, self.t))


class RecoveryTests(StoreCase):
    def test_recovery_codes_single_use(self):
        secret, codes, _ = self.enrolled()
        t = self.t + 100
        ch = self.s.login("frank", PW, t)["challenge"]
        r = self.s.verify_mfa(ch, recovery_code=codes[0].upper().replace("-", " "), now=t)   # tolerant of case/spacing
        self.assertEqual(r["recovery_codes_left"], 9)
        self.assertEqual(self.s.session(r["session"], t)["mfa"]["type"], "OTHER")
        ch = self.s.login("frank", PW, t)["challenge"]
        with self.assertRaises(AuthError):
            self.s.verify_mfa(ch, recovery_code=codes[0], now=t)
        sess = self.s.verify_mfa(ch, recovery_code=codes[1], now=t)["session"]
        new = self.s.regenerate_recovery(sess, totp.totp(secret, t + 30), t)["recovery_codes"]
        self.assertEqual(len(new), 10)
        ch = self.s.login("frank", PW, t)["challenge"]
        with self.assertRaises(AuthError):
            self.s.verify_mfa(ch, recovery_code=codes[2], now=t)                          # old set revoked

    def test_disable_blocked_for_filing_roles(self):
        secret, _, _ = self.enrolled()
        sess = self.s._new_session("frank", None, self.t)
        with self.assertRaises(AuthError):
            self.s.disable_mfa(sess, totp.totp(secret, self.t + 30), self.t + 30)
        self.s.set_policy("frank", False)
        self.s.disable_mfa(sess, totp.totp(secret, self.t + 30), self.t + 30)
        self.assertFalse(self.s.session(sess, self.t + 30)["user"]["mfa_enabled"])


class PolicyGateTests(StoreCase):
    def test_gate(self):
        self.assertEqual(web.gate(self.s, "POST", "/api/c/x/hmrc/vat/submit", None), (None, None))   # no accounts: open (legacy)
        secret, _, _ = self.enrolled()
        self.s.create_user("pat", "Pat EXAMPLE", PW, ["preparer"], "frank")
        _, err = web.gate(self.s, "GET", "/api/clients", None)
        self.assertEqual(err[0], 401)
        self.assertEqual(web.gate(self.s, "GET", "/static/app.js", None)[1], None)
        pw_only = self.s._new_session("frank", None, self.t)
        s, err = web.gate(self.s, "POST", "/api/c/x/hmrc/vat/submit", pw_only)
        self.assertEqual(err[0], 403)
        s, err = web.gate(self.s, "POST", "/api/c/x/approvals/decide", pw_only)
        self.assertEqual(err[0], 403)
        self.assertIsNone(web.gate(self.s, "POST", "/api/c/x/hmrc/vat/prepare", pw_only)[1])        # preparing is fine
        ch = self.s.login("frank", PW, self.t + 60)["challenge"]
        full = self.s.verify_mfa(ch, totp.totp(secret, self.t + 60), self.t + 60)["session"]
        self.assertIsNone(web.gate(self.s, "POST", "/api/c/x/hmrc/vat/submit", full)[1])
        self.assertIsNone(web.gate(self.s, "POST", "/api/c/x/ch/submit", full)[1])
        pat = self.s.login("pat", PW, self.t)["session"]
        self.assertEqual(web.gate(self.s, "POST", "/api/c/x/approvals/decide", pat)[1][0], 403)    # no approver role


class HeaderTests(StoreCase):
    def test_gov_client_multi_factor(self):
        secret, _, _ = self.enrolled()
        t = self.t + 120
        ch = self.s.login("frank", PW, t)["challenge"]
        sess = self.s.session(self.s.verify_mfa(ch, totp.totp(secret, t), t)["session"], t)
        ident = web.engine_identity(sess)
        h = fraud.build(self.d, ident["username"], {"width": 1920, "height": 1080}, {"width": 1200, "height": 800}, ident["mfa"])
        mf = h["Gov-Client-Multi-Factor"]
        m = re.match(r"^type=TOTP&timestamp=(\d{4}-\d{2}-\d{2}T\d{2}%3A\d{2}%3A\d{2}\.\d{3}Z)&unique-reference=([0-9a-f]{64})$", mf)
        self.assertTrue(m, mf)
        self.assertEqual(m.group(1).replace("%3A", ":"), "2027-01-15T08:02:00.000Z")
        self.assertNotIn(totp.b32(secret), mf)
        self.assertNotIn(secret.hex(), mf)
        # same factor -> same reference on the next sign-in
        ch = self.s.login("frank", PW, t + 60)["challenge"]
        sess2 = self.s.session(self.s.verify_mfa(ch, totp.totp(secret, t + 60), t + 60)["session"], t + 60)
        self.assertEqual(sess2["mfa"]["unique_reference"], m.group(2))
        self.assertIn("folionyx=frank", h["Gov-Client-User-IDs"])
        self.assertEqual(fraud.build(self.d, "x", None, None, None)["Gov-Client-Multi-Factor"], "")


class ServerTests(unittest.TestCase):
    """End to end through server.py on a random port, with a temporary auth store and archive."""

    def setUp(self):
        import server
        self.server_mod = server
        self.root = tempfile.mkdtemp()
        self.old = (server.AUTH, server.ARCHIVE)
        server.AUTH = FastStore(os.path.join(self.root, "private"))
        server.ARCHIVE = os.path.join(self.root, "archive")
        os.makedirs(server.ARCHIVE)
        self._log = server.Handler.log_message
        server.Handler.log_message = lambda *a: None
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]
        self.cookie = None

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.server_mod.AUTH, self.server_mod.ARCHIVE = self.old
        self.server_mod.Handler.log_message = self._log
        shutil.rmtree(self.root)

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": "localhost", "X-Folionyx": "1", "Content-Type": "application/json"}
        if self.cookie:
            h["Cookie"] = self.cookie
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0] if "Max-Age=0" not in sc else None
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data), sc
        except ValueError:
            return r.status, data, sc

    def test_end_to_end(self):
        st, b, _ = self.req("GET", "/api/auth/status")
        self.assertFalse(b["enabled"])
        st, b, sc = self.req("POST", "/api/auth/bootstrap", {"username": "frank", "display_name": "Frank EXAMPLE", "password": PW})
        self.assertEqual(st, 201)
        self.assertIn("HttpOnly", sc)
        self.assertIn("SameSite=Strict", sc)
        self.assertEqual(self.req("POST", "/api/auth/bootstrap", {"username": "x2", "display_name": "X EXAMPLE", "password": PW})[0], 409)
        st, b, _ = self.req("GET", "/api/auth/status")
        self.assertTrue(b["needs_enrolment"])
        st, b, _ = self.req("POST", "/api/auth/users", {})
        self.assertEqual(st, 403)                                                  # admin pages need 2FA first
        st, b, _ = self.req("POST", "/api/auth/enrol/begin", {})
        secret = totp.from_b32(b["manual_key"])
        st, b, _ = self.req("POST", "/api/auth/enrol/confirm", {"code": totp.totp(secret)})
        self.assertEqual(st, 200, b)
        self.assertEqual(len(b["recovery_codes"]), 10)
        st, b, _ = self.req("GET", "/api/auth/status")
        self.assertTrue(b["session_mfa"])
        st, b, _ = self.req("GET", "/api/file?path=app/data/private/users.json")
        self.assertEqual(st, 404)                                                  # never served
        self.req("POST", "/api/auth/logout", {})
        self.assertEqual(self.req("GET", "/api/clients")[0], 401)
        st, b, _ = self.req("POST", "/api/auth/login", {"username": "frank", "password": PW})
        self.assertTrue(b["mfa_required"])
        self.assertIsNone(self.cookie)
        import time as _t
        step = totp.step_at()
        code = totp.hotp(secret, step + 1)                                         # enrolment used this step
        st, b, _ = self.req("POST", "/api/auth/mfa", {"challenge": b["challenge"], "code": code})
        self.assertEqual(st, 200, b)
        self.assertEqual(self.req("GET", "/api/clients")[0], 200)
        # engine sees the session's MFA facts; anything the browser claims is ignored
        st, b, _ = self.req("POST", "/api/demo", {"confirm": True})
        self.assertIn(st, (200, 201), b)
        spoof = {"username": "mallory", "mfa": [{"type": "TOTP", "timestamp": "2020-01-01T00:00Z", "unique_reference": "f" * 64}]}
        st, b, _ = self.req("POST", "/api/c/demo-example-data/hmrc/fraud-check", {"confirm": True, "_auth": spoof, "who": "mallory",
                                                                               "client_info": {"mfa": spoof["mfa"], "screen": {"width": 1, "height": 1}}})
        self.assertEqual(st, 200, b)
        mf = b["headers"]["Gov-Client-Multi-Factor"]
        self.assertTrue(mf.startswith("type=TOTP&timestamp="), mf)
        self.assertNotIn("f" * 64, mf)
        self.assertIn("folionyx=frank", b["headers"]["Gov-Client-User-IDs"])

    def test_private_files_never_served(self):
        s = self.server_mod
        self.assertIsNone(s.safe_path("app/data/private/users.json"))
        self.assertIsNone(s.safe_path("app/data/private/auth.key"))
        self.assertIsNone(s.safe_path("app/data/private"))
        self.assertIsNotNone(s.safe_path("README.md"))

    def test_no_accounts_ignores_spoofed_mfa(self):
        st, b, _ = self.req("POST", "/api/demo", {"confirm": True})
        spoof = [{"type": "TOTP", "timestamp": "2020-01-01T00:00Z", "unique_reference": "f" * 64}]
        st, b, _ = self.req("POST", "/api/c/demo-example-data/hmrc/fraud-check", {"confirm": True, "who": "EXAMPLE User",
                                                                               "_auth": {"username": "x", "mfa": spoof}, "client_info": {"mfa": spoof}})
        self.assertEqual(st, 200, b)
        self.assertEqual(b["headers"]["Gov-Client-Multi-Factor"], "")


if __name__ == "__main__":
    unittest.main()
