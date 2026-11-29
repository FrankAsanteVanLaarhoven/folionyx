"""Open Banking account information (AIS) connectors - DISABLED until a provider contract and credentials exist.

Folionyx never stores provider credentials in files. Each connector reads environment variables only and stays
disabled unless FOLIONYX_OPENBANKING=1 is also set. Until then, use statement files (CSV / OFX / QFX / CAMT.053).

Provider            Env vars                                           Notes (verify before contracting)
TrueLayer           TRUELAYER_CLIENT_ID, TRUELAYER_CLIENT_SECRET,      Data API v1; sandbox auth.truelayer-sandbox.com /
                    TRUELAYER_ENV=sandbox|live                          api.truelayer-sandbox.com; consent via auth link, 90-day
                                                                        re-consent rules apply.
Yapily              YAPILY_APPLICATION_UUID, YAPILY_APPLICATION_SECRET  api.yapily.com; HTTP basic auth with application key/secret;
                                                                        consents per institution.
GoCardless Bank     GOCARDLESS_BAD_SECRET_ID, GOCARDLESS_BAD_SECRET_KEY bankaccountdata.gocardless.com/api/v2; NOTE: GoCardless
Account Data                                                            stopped accepting new Bank Account Data sign-ups in July 2025,
                                                                        so this only works for an existing account.
"""
import os

PROVIDERS = {
    "truelayer": {"name": "TrueLayer", "env": ["TRUELAYER_CLIENT_ID", "TRUELAYER_CLIENT_SECRET"],
                  "endpoints": {"sandbox_auth": "https://auth.truelayer-sandbox.com", "sandbox_api": "https://api.truelayer-sandbox.com/data/v1",
                                "accounts": "/accounts", "transactions": "/accounts/{account_id}/transactions"}},
    "yapily": {"name": "Yapily", "env": ["YAPILY_APPLICATION_UUID", "YAPILY_APPLICATION_SECRET"],
               "endpoints": {"api": "https://api.yapily.com", "accounts": "/accounts", "transactions": "/accounts/{account_id}/transactions"}},
    "gocardless": {"name": "GoCardless Bank Account Data", "env": ["GOCARDLESS_BAD_SECRET_ID", "GOCARDLESS_BAD_SECRET_KEY"],
                   "endpoints": {"api": "https://bankaccountdata.gocardless.com/api/v2", "token": "/token/new/", "requisitions": "/requisitions/",
                                 "transactions": "/accounts/{account_id}/transactions/"},
                   "warning": "GoCardless closed Bank Account Data to new sign-ups in July 2025."},
}


def status():
    master = os.environ.get("FOLIONYX_OPENBANKING") == "1"
    out = []
    for key, p in PROVIDERS.items():
        have = all(os.environ.get(v) for v in p["env"])
        out.append({"provider": key, "name": p["name"], "env_vars": p["env"], "credentials_present": have,
                    "enabled": bool(master and have), "warning": p.get("warning"),
                    "state": "enabled" if master and have else ("credentials present - set FOLIONYX_OPENBANKING=1 to enable" if have else "disabled - no credentials")})
    return out


class ConnectorDisabled(RuntimeError):
    pass


def connector(provider):
    st = {s["provider"]: s for s in status()}.get(provider)
    if not st:
        raise ConnectorDisabled("Unknown provider %s" % provider)
    if not st["enabled"]:
        raise ConnectorDisabled("%s is disabled: %s. Import a statement file instead." % (st["name"], st["state"]))
    raise ConnectorDisabled("%s: live account-information calls are not implemented yet. They need a signed provider contract, "
                            "the provider's consent journey and a security review. Import a statement file instead." % st["name"])
