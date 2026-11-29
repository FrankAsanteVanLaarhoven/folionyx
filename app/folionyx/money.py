"""Money helpers. Amounts are held as integer pence (minor units) everywhere in the engine."""
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN, ROUND_CEILING, ROUND_FLOOR, InvalidOperation

TWO = Decimal("0.01")


def to_pence(value):
    """Parse '1,234.56', '£12', '(45.00)', 12.5, Decimal -> int pence (half-up)."""
    if value is None or value == "":
        return 0
    if isinstance(value, int):
        return value * 100
    s = str(value).strip().replace(",", "").replace("£", "").replace("GBP", "").strip()
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.endswith(" CR") or s.endswith("CR"):
        neg, s = True, s.replace("CR", "").strip()
    if s.endswith(" DR") or s.endswith("DR"):
        s = s.replace("DR", "").strip()
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError("Not a money amount: %r" % value)
    p = int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return -p if neg else p


def fmt(pence, symbol=""):
    if pence is None:
        return ""
    neg = pence < 0
    p = abs(int(pence))
    s = "%s%s.%02d" % (symbol, "{:,}".format(p // 100), p % 100)
    return "-" + s if neg else s


def dec(pence):
    return (Decimal(int(pence)) / 100).quantize(TWO)


def pounds_float(pence):
    return float(dec(pence))


def vat_on(net_pence, rate_pct):
    """VAT on a net line, rounded half-up to the penny (HMRC allows line or invoice rounding; be consistent)."""
    return int((Decimal(net_pence) * Decimal(str(rate_pct)) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round_down_pound(pence):
    """Whole pounds, truncated toward zero (VAT boxes 6-9 and taxable pay)."""
    q = abs(int(pence)) // 100
    return -q if pence < 0 else q


def d(x):
    return Decimal(str(x))


def r2_down(x):
    return Decimal(x).quantize(TWO, rounding=ROUND_FLOOR)


def r2_up(x):
    return Decimal(x).quantize(TWO, rounding=ROUND_CEILING)


def r2_half_down(x):
    """Nearest penny; exactly half a penny or less rounds down (NIC exact-percentage rule)."""
    x = Decimal(x)
    q = x.quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
    whole = q.quantize(TWO, rounding=ROUND_FLOOR)
    frac = q - whole
    return whole + TWO if frac > Decimal("0.005") else whole
