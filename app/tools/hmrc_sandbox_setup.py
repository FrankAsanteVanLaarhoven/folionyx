"""HMRC SANDBOX set-up helper (never production).

Gets an application-restricted token with HMRC_CLIENT_ID / HMRC_CLIENT_SECRET (environment only), then uses the
Create Test User API to create a sandbox organisation with MTD VAT and an individual with MTD Income Tax. The test
users' sign-in details are written ONLY to the file given with --out (mode 0600). Stdout shows statuses and
non-secret identifiers (VRN, NINO), never client credentials, user IDs or passwords.

  python3 app/tools/hmrc_sandbox_setup.py --out /path/private/hmrc-sandbox-test-users.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from folionyx.hmrc import env, oauth  # noqa: E402
from folionyx.transport import UrllibTransport  # noqa: E402

ORG_SERVICES = ["mtd-vat", "corporation-tax", "paye-for-employers"]
IND_SERVICES = ["national-insurance", "self-assessment", "mtd-income-tax"]
SHOW = {"organisation": ("vrn", "ctUtr", "empRef", "companyRegistrationNumber"), "individual": ("nino", "saUtr", "mtdItId")}


def write_private(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(path + ".tmp", path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        print("WARNING: this filesystem does not allow chmod 600 - permissions are set by the mount")
    return oct(os.stat(path).st_mode & 0o777)


def create(t, token, kind, services):
    r = t.request("POST", env()[1]["api"] + "/create-test-user/%s" % ("organisations" if kind == "organisation" else "individuals"),
                  {"Accept": "application/vnd.hmrc.1.0+json", "Content-Type": "application/json", "Authorization": "Bearer " + token},
                  json.dumps({"serviceNames": services}))
    return r.status, r.json() if r.body else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if env()[0] != "sandbox":
        sys.exit("Refusing: this helper runs against the HMRC sandbox only (unset HMRC_ENV / HMRC_ALLOW_PRODUCTION).")
    t = UrllibTransport(30)
    try:
        token = oauth.application_token(t)
    except oauth.NotAuthorised as e:
        sys.exit("application token: %s" % e)
    print("application token: ok (client_credentials, sandbox)")
    existing = {}
    if os.path.exists(a.out):
        with open(a.out) as f:
            existing = json.load(f)
    out = dict(existing, environment="sandbox", api=env()[1]["api"])
    for kind, services in (("organisation", ORG_SERVICES), ("individual", IND_SERVICES)):
        if existing.get(kind, {}).get("userId"):
            print("%s: already created earlier - reusing (%s)" % (kind, ", ".join("%s=%s" % (k, existing[kind].get(k)) for k in SHOW[kind] if existing[kind].get(k))))
            continue
        status, body = create(t, token, kind, services)
        if status in (200, 201):
            out[kind] = dict(body, services=services)
            print("%s: created (HTTP %s; %s)" % (kind, status, ", ".join("%s=%s" % (k, body.get(k)) for k in SHOW[kind] if body.get(k))))
        else:
            print("%s: HTTP %s %s" % (kind, status, (body.get("code") or "") + " " + (body.get("message") or "")[:200]))
            out.setdefault("errors", {})[kind] = {"status": status, "code": body.get("code"), "message": body.get("message")}
    mode = write_private(a.out, out)
    print("test-user details written to the private file (mode %s)" % mode)


if __name__ == "__main__":
    main()
