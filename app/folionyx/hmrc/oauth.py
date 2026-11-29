"""HMRC OAuth 2.0 (authorization code grant, user-restricted endpoints) with PKCE.

Credentials come from environment variables only: HMRC_CLIENT_ID, HMRC_CLIENT_SECRET.
Tokens are held in memory for the life of the server process and are never written to disk; after a restart the
user signs in to HMRC again. (Access tokens last 4 hours; refresh tokens are single use and expire after 18 months.)
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
from urllib.parse import urlencode

from . import env
from ..transport import UrllibTransport

_lock = threading.Lock()
_pending = {}   # state -> {verifier, scope, redirect_uri, client, created}
_tokens = {}    # (client, scope) -> token dict


class NotAuthorised(RuntimeError):
    pass


def _client_id():
    cid = os.environ.get("HMRC_CLIENT_ID")
    if not cid:
        raise NotAuthorised("HMRC_CLIENT_ID is not set. Register an application on the HMRC Developer Hub and export the sandbox client ID.")
    return cid


def _client_secret():
    s = os.environ.get("HMRC_CLIENT_SECRET")
    if not s:
        raise NotAuthorised("HMRC_CLIENT_SECRET is not set (export it in the shell that starts Folionyx; never put it in a file).")
    return s


def redirect_uri(port):
    """The OAuth redirect URI. HMRC needs an exact match with a URI registered on the Developer Hub application, so
    HMRC_REDIRECT_URI (if set) wins; otherwise http://localhost:<port>/oauth/hmrc/callback (port 8080 by default)."""
    return os.environ.get("HMRC_REDIRECT_URI") or "http://localhost:%d/oauth/hmrc/callback" % port


def _token_error(r):
    try:
        err = (r.json() or {}).get("error") or ""
    except Exception:
        err = ""
    hint = ""
    if err == "invalid_client":
        hint = (" - HMRC rejected the client ID / secret pair. Check HMRC_CLIENT_ID is the app's Client ID and HMRC_CLIENT_SECRET is a"
                " secret generated on the app's 'Client secrets' page (not the Application ID), both from the SANDBOX app.")
    elif err == "invalid_scope":
        hint = " - the application is not subscribed to an API that grants this scope."
    return "%s%s%s" % (r.status, (" " + err) if err else "", hint)


def authorize_url(client, scope, redirect_uri):
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    with _lock:
        _pending[state] = {"verifier": verifier, "scope": scope, "redirect_uri": redirect_uri, "client": client, "created": time.time()}
    q = {"response_type": "code", "client_id": _client_id(), "scope": scope, "state": state, "redirect_uri": redirect_uri,
         "code_challenge": challenge, "code_challenge_method": "S256"}
    return env()[1]["www"] + "/oauth/authorize?" + urlencode(q), state


def exchange(code, state, transport=None):
    with _lock:
        p = _pending.pop(state, None)
    if not p:
        raise NotAuthorised("Unknown or expired sign-in attempt (state mismatch). Start again.")
    if time.time() - p["created"] > 600:
        raise NotAuthorised("The HMRC authorisation code has expired (10 minutes). Start again.")
    body = urlencode({"client_secret": _client_secret(), "client_id": _client_id(), "grant_type": "authorization_code",
                      "redirect_uri": p["redirect_uri"], "code": code, "code_verifier": p["verifier"]})
    r = (transport or UrllibTransport()).request("POST", env()[1]["api"] + "/oauth/token",
                                                 {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, body)
    if r.status != 200:
        raise NotAuthorised("HMRC token exchange failed (%s)" % _token_error(r))
    tok = r.json()
    tok["obtained"] = time.time()
    tok["scope_requested"] = p["scope"]
    with _lock:
        _tokens[(p["client"], p["scope"])] = tok
    return {"client": p["client"], "scope": p["scope"], "expires_in": tok.get("expires_in")}


def _refresh(key, tok, transport=None):
    body = urlencode({"client_secret": _client_secret(), "client_id": _client_id(), "grant_type": "refresh_token",
                      "refresh_token": tok["refresh_token"]})
    r = (transport or UrllibTransport()).request("POST", env()[1]["api"] + "/oauth/token",
                                                 {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, body)
    if r.status != 200:
        with _lock:
            _tokens.pop(key, None)
        raise NotAuthorised("HMRC session expired. Sign in to HMRC again.")
    new = r.json()
    new["obtained"] = time.time()
    with _lock:
        _tokens[key] = new
    return new


def access_token(client, scope, transport=None):
    key = (client, scope)
    with _lock:
        tok = _tokens.get(key)
        if not tok:   # one sign-in can grant several scopes ("read:vat write:vat"); use any token whose scopes cover this one
            want = set(scope.split())
            for (c, sc), t in _tokens.items():
                if c == client and want <= set(sc.split()):
                    key, tok = (c, sc), t
                    break
    if not tok:
        raise NotAuthorised("Not signed in to HMRC for %s. Use 'Connect to HMRC' first." % scope)
    if time.time() > tok["obtained"] + int(tok.get("expires_in", 14400)) - 60:
        tok = _refresh(key, tok, transport)
    return tok["access_token"]


def application_token(transport=None, scope=""):
    """Client-credentials token for application-restricted endpoints (e.g. Test Fraud Prevention Headers API)."""
    body = urlencode({"client_secret": _client_secret(), "client_id": _client_id(), "grant_type": "client_credentials", "scope": scope})
    r = (transport or UrllibTransport()).request("POST", env()[1]["api"] + "/oauth/token",
                                                 {"Content-Type": "application/x-www-form-urlencoded"}, body)
    if r.status != 200:
        raise NotAuthorised("Could not get an application token (%s)" % _token_error(r))
    return r.json()["access_token"]


def connected(client):
    with _lock:
        return sorted(scope for (c, scope) in _tokens if c == client)


def set_token_for_tests(client, scope, token):
    with _lock:
        _tokens[(client, scope)] = {"access_token": token, "expires_in": 14400, "obtained": time.time(), "refresh_token": "r"}


def clear():
    with _lock:
        _tokens.clear()
        _pending.clear()
