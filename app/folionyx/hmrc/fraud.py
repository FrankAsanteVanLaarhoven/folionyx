"""HMRC fraud prevention headers for connection method DESKTOP_APP_DIRECT.

Folionyx runs on the user's own computer and calls HMRC directly from that machine, which is HMRC's
DESKTOP_APP_DIRECT connection method. Screen and window values come from the browser that drives the local UI.
Validate the output with HMRC's Test Fraud Prevention Headers API before applying for production credentials.
"""
import datetime
import getpass
import hashlib
import os
import platform
import socket
import time
import uuid
from urllib.parse import quote

from .. import __version__

CONNECTION_METHOD = "DESKTOP_APP_DIRECT"

REQUIRED = ["Gov-Client-Connection-Method", "Gov-Client-Device-ID", "Gov-Client-Local-IPs", "Gov-Client-Local-IPs-Timestamp",
            "Gov-Client-MAC-Addresses", "Gov-Client-Multi-Factor", "Gov-Client-Screens", "Gov-Client-Timezone", "Gov-Client-User-Agent",
            "Gov-Client-User-IDs", "Gov-Client-Window-Size", "Gov-Vendor-License-IDs", "Gov-Vendor-Product-Name", "Gov-Vendor-Version"]


def _pct(s):
    return quote(str(s), safe="")


def device_id(data_dir):
    """A persistent random UUID for this installation (not a credential)."""
    os.makedirs(data_dir, exist_ok=True)
    p = os.path.join(data_dir, "device-id.txt")
    if os.path.exists(p):
        with open(p) as f:
            v = f.read().strip()
            if v:
                return v
    v = str(uuid.uuid4())
    with open(p, "w") as f:
        f.write(v)
    return v


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # TEST-NET address: no packet is sent for UDP connect
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for fam, _, _, _, addr in socket.getaddrinfo(socket.gethostname(), None):
            ip = addr[0].split("%")[0]
            if not ip.startswith("127.") and ip != "::1":
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips)


def mac_addresses():
    n = uuid.getnode()
    if (n >> 40) & 1:  # multicast bit set => uuid made up a random number, not a real MAC
        return []
    return [":".join("%02x" % ((n >> s) & 0xFF) for s in range(40, -1, -8))]


def timezone():
    off = -time.altzone if time.localtime().tm_isdst > 0 else -time.timezone
    sign = "+" if off >= 0 else "-"
    off = abs(off)
    return "UTC%s%02d:%02d" % (sign, off // 3600, (off % 3600) // 60)


def build(data_dir, user_name, screen=None, window=None, mfa=None):
    """screen: {width, height, scaling_factor, colour_depth}; window: {width, height} - from the browser.
    mfa: list of {type: TOTP|AUTH_CODE|OTHER, timestamp, unique_reference} or None if the user did not use MFA."""
    screen = screen or {}
    window = window or {}
    t = datetime.datetime.now(datetime.timezone.utc)
    now = t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (t.microsecond // 1000)
    install = device_id(data_dir)
    os_family = {"Darwin": "macOS", "Windows": "Windows", "Linux": "Linux"}.get(platform.system(), platform.system())
    os_version = platform.mac_ver()[0] if platform.system() == "Darwin" else platform.release()
    model = platform.machine()
    h = {
        "Gov-Client-Connection-Method": CONNECTION_METHOD,
        "Gov-Client-Device-ID": install,
        "Gov-Client-Local-IPs": ",".join(_pct(i) for i in local_ips()),
        "Gov-Client-Local-IPs-Timestamp": now,
        "Gov-Client-MAC-Addresses": ",".join(_pct(m) for m in mac_addresses()),
        "Gov-Client-Multi-Factor": ",".join("type=%s&timestamp=%s&unique-reference=%s" % (_pct(m["type"]), _pct(m["timestamp"]), _pct(m["unique_reference"]))
                                            for m in (mfa or [])),
        "Gov-Client-Screens": "width=%s&height=%s&scaling-factor=%s&colour-depth=%s" % (
            int(screen.get("width") or 0), int(screen.get("height") or 0), screen.get("scaling_factor") or 1, int(screen.get("colour_depth") or 24)),
        "Gov-Client-Timezone": timezone(),
        "Gov-Client-User-Agent": "os-family=%s&os-version=%s&device-manufacturer=%s&device-model=%s" % (
            _pct(os_family), _pct(os_version or "unknown"), _pct("Apple" if os_family == "macOS" else "unknown"), _pct(model or "unknown")),
        "Gov-Client-User-IDs": "os=%s&folionyx=%s" % (_pct(getpass.getuser()), _pct(user_name or "unknown")),
        "Gov-Client-Window-Size": "width=%s&height=%s" % (int(window.get("width") or 0), int(window.get("height") or 0)),
        "Gov-Vendor-License-IDs": "folionyx=%s" % hashlib.sha256(install.encode()).hexdigest(),
        "Gov-Vendor-Product-Name": _pct("Folionyx"),
        "Gov-Vendor-Version": "folionyx=%s" % _pct(__version__),
    }
    return h


def problems(headers):
    """Local sanity checks (HMRC's validator is authoritative)."""
    out = []
    for k in REQUIRED:
        if k not in headers:
            out.append("%s missing" % k)
    if headers.get("Gov-Client-Connection-Method") != "DESKTOP_APP_DIRECT":
        out.append("connection method must be DESKTOP_APP_DIRECT for this app")
    if not headers.get("Gov-Client-Local-IPs"):
        out.append("no local IP address found")
    if "width=0" in headers.get("Gov-Client-Screens", ""):
        out.append("screen size not supplied by the browser")
    if "width=0" in headers.get("Gov-Client-Window-Size", ""):
        out.append("window size not supplied by the browser")
    if not headers.get("Gov-Client-MAC-Addresses"):
        out.append("no MAC address available (HMRC may accept an empty value with an explanation; check the validator)")
    return out
