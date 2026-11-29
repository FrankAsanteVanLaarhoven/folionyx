"""HMRC Making Tax Digital and RTI. Sandbox by default; production only with HMRC_ENV=production AND HMRC_ALLOW_PRODUCTION=1."""
import os

SANDBOX = {"api": "https://test-api.service.hmrc.gov.uk", "www": "https://test-www.tax.service.gov.uk"}
PRODUCTION = {"api": "https://api.service.hmrc.gov.uk", "www": "https://www.tax.service.gov.uk"}


def env():
    if os.environ.get("HMRC_ENV") == "production" and os.environ.get("HMRC_ALLOW_PRODUCTION") == "1":
        return "production", PRODUCTION
    return "sandbox", SANDBOX


def credentials_present():
    return bool(os.environ.get("HMRC_CLIENT_ID") and os.environ.get("HMRC_CLIENT_SECRET"))
