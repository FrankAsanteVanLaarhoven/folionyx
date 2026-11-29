"""HTTP glue for the sign-in API (used by server.py). Routes under /api/auth/; session in an HttpOnly, SameSite=Strict
cookie. gate() decides whether a request may proceed and what identity / MFA facts the engine receives."""
import re

from . import AuthError

COOKIE = "folionyx_session"
OPEN_GET = {"/api/info", "/api/auth/status"}
OPEN_POST = {"/api/auth/login", "/api/auth/mfa", "/api/auth/bootstrap", "/api/auth/logout"}
FILING_RE = re.compile(r"^/api/c/[^/]+/(approvals/decide|(?:[a-z0-9-]+/)*submit)$")


def cookie_token(header):
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v
    return None


def set_cookie(token, clear=False):
    if clear:
        return "%s=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0" % COOKIE
    return "%s=%s; Path=/; HttpOnly; SameSite=Strict" % (COOKIE, token)


def status(store, token):
    s = store.session(token) if token else None
    out = {"enabled": store.enabled(), "signed_in": bool(s), "policy": store.policy()}
    if s:
        out["user"] = s["user"]
        out["session_mfa"] = bool(s["mfa"])
        out["session_mfa_type"] = (s["mfa"] or {}).get("type")
        out["mfa_required"] = s["mfa_required"]
        out["needs_enrolment"] = s["mfa_required"] and not s["user"]["mfa_enabled"]
    return out


def gate(store, method, path, token):
    """Return (session_or_None, error_or_None). error = (status, message)."""
    if not store.enabled():
        return None, None
    if method == "GET" and (path in OPEN_GET or not path.startswith("/api/")):
        return store.session(token) if token else None, None
    if method == "POST" and path in OPEN_POST:
        return store.session(token) if token else None, None
    s = store.session(token) if token else None
    if not s:
        return None, (401, "Sign in to Folionyx first.")
    if method == "POST" and path.startswith("/api/auth/"):
        return s, None
    if method == "POST" and FILING_RE.match(path):
        roles = s["user"]["roles"]
        need = "approver" if path.endswith("/approvals/decide") else "submitter"
        if need not in roles:
            return s, (403, "Your account does not have the %s role." % need)
        if s["mfa_required"] and not s["mfa"]:
            if not s["user"]["mfa_enabled"]:
                return s, (403, "Approving or submitting filings needs two-factor sign-in. Set up an authenticator app under Account & security.")
            return s, (403, "Sign out and sign in again with your authenticator code to approve or submit filings.")
    return s, None


def engine_identity(s):
    """What the engine is told about the signed-in person (never from the browser)."""
    if not s:
        return None
    return {"username": s["user"]["username"], "display_name": s["user"]["display_name"],
            "mfa": [s["mfa"]] if s["mfa"] else []}


def handle(store, path, data, token):
    """POST /api/auth/* -> (status, body, cookie_header_or_None)."""
    sub = path[len("/api/auth/"):]
    s = store.session(token) if token else None
    me = s["user"]["username"] if s else None
    try:
        if sub == "bootstrap":
            if store.enabled():
                raise AuthError("Accounts already exist. Ask an admin to add you.", 409)
            u = store.create_user(data.get("username"), data.get("display_name"), data.get("password"), None)
            r = store.login(u["username"], data.get("password"))
            return 201, {"user": u, "enrolment_required": r.get("enrolment_required")}, set_cookie(r["session"])
        if sub == "login":
            r = store.login(data.get("username"), data.get("password"))
            if r["mfa_required"]:
                return 200, {"mfa_required": True, "challenge": r["challenge"]}, None
            return 200, {"mfa_required": False, "enrolment_required": r["enrolment_required"]}, set_cookie(r["session"])
        if sub == "mfa":
            r = store.verify_mfa(data.get("challenge"), data.get("code"), recovery_code=data.get("recovery_code"))
            return 200, {"signed_in": True, "recovery_codes_left": r["recovery_codes_left"]}, set_cookie(r["session"])
        if sub == "logout":
            store.logout(token)
            return 200, {"signed_in": False}, set_cookie("", clear=True)
        if not s:
            raise AuthError("Sign in first.", 401)
        if sub == "enrol/begin":
            return 200, store.begin_enrolment(token), None
        if sub == "enrol/confirm":
            return 200, store.confirm_enrolment(token, data.get("code")), None
        if sub == "mfa/disable":
            return 200, store.disable_mfa(token, data.get("code")), None
        if sub == "recovery/regenerate":
            return 200, store.regenerate_recovery(token, data.get("code")), None
        if sub == "password":
            store.change_password(me, data.get("current"), data.get("new"))
            return 200, {"changed": True}, None
        admin_ops = {"users", "users/create", "users/roles", "users/reset-mfa", "policy"}
        if sub in admin_ops and s["mfa_required"] and not s["mfa"]:
            raise AuthError("Admin changes need a two-factor sign-in.", 403)
        if sub == "users":
            return 200, {"users": store.list_users(me)}, None
        if sub == "users/create":
            return 201, store.create_user(data.get("username"), data.get("display_name"), data.get("password"), data.get("roles"), me), None
        if sub == "users/roles":
            return 200, store.set_roles(me, data.get("username"), data.get("roles")), None
        if sub == "users/reset-mfa":
            return 200, store.admin_reset_mfa(me, data.get("username")), None
        if sub == "policy":
            return 200, store.set_policy(me, data.get("mfa_required_for_filing_roles")), None
        return 404, {"error": "Not found"}, None
    except AuthError as e:
        return e.code, {"error": str(e)}, None
