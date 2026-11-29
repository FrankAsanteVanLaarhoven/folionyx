"""HTTP transport. Real calls use urllib; tests and offline demos use MockTransport with recorded responses."""
import json
import urllib.error
import urllib.request


class HttpResponse:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers or {}, body or b""

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8") or "null")
        except ValueError:
            return {"raw": self.body.decode("utf-8", "replace")}

    @property
    def text(self):
        return self.body.decode("utf-8", "replace")


class UrllibTransport:
    def __init__(self, timeout=30):
        self.timeout = timeout

    def request(self, method, url, headers=None, body=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return HttpResponse(r.status, dict(r.headers), r.read())
        except urllib.error.HTTPError as e:
            return HttpResponse(e.code, dict(e.headers or {}), e.read())


class MockTransport:
    """routes: {(METHOD, url_prefix_or_path_fragment): (status, body_dict_or_str)}; every call is recorded."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, headers=None, body=None):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body})
        best = None
        for (m, frag), resp in self.routes.items():
            if m == method and frag in url and (best is None or len(frag) > len(best[0])):
                best = (frag, resp)
        if not best:
            return HttpResponse(404, {}, b'{"code":"MATCHING_RESOURCE_NOT_FOUND"}')
        status, payload = best[1]
        raw = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
        return HttpResponse(status, {"Content-Type": "application/json"}, raw.encode("utf-8") if isinstance(raw, str) else raw)
