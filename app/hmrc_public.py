"""Fixed public sources only. Never forward browser cookies or client identifiers."""
from urllib.request import HTTPRedirectHandler, Request, build_opener

SOURCES = {
    "guide": "https://www.gov.uk/api/content/self-assessment-tax-returns",
    "changes": "https://raw.githubusercontent.com/hmrc/income-tax-mtd-changelog/main/README.md",
}
LIMIT = 1_500_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_public(key):
    request = Request(SOURCES[key], headers={"User-Agent": "Folionyx-Public-Updates/1"})
    with build_opener(NoRedirect()).open(request, timeout=8) as response:
        content = response.read(LIMIT + 1)
        if response.status != 200 or len(content) > LIMIT:
            raise ValueError("Unexpected response")
        return content.decode("utf-8")
