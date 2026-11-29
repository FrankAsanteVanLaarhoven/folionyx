"""Generate a client's obligations calendar from its jurisdiction pack(s)."""
import datetime

from .. import jurisdictions as J
from ..jurisdictions import dates as D

STAGGER = {1: (3, 6, 9, 12), 2: (1, 4, 7, 10), 3: (2, 5, 8, 11)}   # DERIVED - see the GB pack note
REMINDER_DAYS = (30, 14, 7, 1)


def _d(s):
    return datetime.date.fromisoformat(s) if isinstance(s, str) else s


def applies(ob, entity):
    a = ob.get("applies") or {}
    if a.get("legal_forms") and entity.get("legal_form") not in a["legal_forms"]:
        return False
    flags = dict(entity.get("flags") or {})
    flags["listed"] = bool(entity.get("listed"))
    for req in a.get("requires", []):
        if not flags.get(req):
            return False
    return True


def _year_ends(entity, y0, y1):
    ye = entity.get("year_end")
    if not ye:
        return None
    m, d = int(ye[:2]), int(ye[3:])
    out = []
    for y in range(y0, y1 + 1):
        out.append(datetime.date(y, m, min(d, D.last_day(y, m))))
    return out


def _anchors(ob, entity, y0, y1):
    """Return (list of (period_start, period_end, ref_year), missing-data message or None)."""
    due = ob["due"]
    rule, anchor = due.get("rule"), due.get("anchor")
    freq = ob.get("frequency")
    if rule == "fixed":
        if freq in ("annual",) and due.get("year", "").startswith("tax_year"):
            return [(datetime.date(y - 1, 4, 6), datetime.date(y, 4, 5), y) for y in range(y0, y1 + 1)], None
        return [(datetime.date(y, 1, 1), datetime.date(y, 12, 31), y) for y in range(y0, y1 + 1)], None
    if rule == "tax_month_day":
        out = []
        for y in range(y0, y1 + 1):
            for m in range(1, 13):
                end = datetime.date(y, m, 5)
                start = D.add_months(end, -1) + datetime.timedelta(days=1)
                out.append((start, end, y))
        return out, None
    if anchor == "period_end":
        yes = _year_ends(entity, y0, y1)
        if yes is None:
            return [], "year_end needed"
        return [(D.add_months(e, -12, "same_or_last") + datetime.timedelta(days=1), e, e.year) for e in yes], None
    if anchor == "review_period_end":
        rd = entity.get("cs01_review_date") or (entity.get("incorporated") or "")[5:]
        if not rd:
            return [], "incorporation date or cs01_review_date needed"
        m, d = int(rd[:2]), int(rd[3:])
        return [(None, datetime.date(y, m, min(d, D.last_day(y, m))), y) for y in range(y0, y1 + 1)], None
    if anchor == "vat_quarter_end":
        st = entity.get("vat_stagger")
        if st not in STAGGER:
            return [], "vat_stagger needed (or use the HMRC obligations API)"
        out = []
        for y in range(y0, y1 + 1):
            for m in STAGGER[st]:
                e = datetime.date(y, m, D.last_day(y, m))
                out.append((D.add_months(e, -3, "same_or_last") + datetime.timedelta(days=1), e, y))
        return out, None
    if anchor == "calendar_quarter_end":
        return [(datetime.date(y, m - 2, 1), datetime.date(y, m, D.last_day(y, m)), y) for y in range(y0, y1 + 1) for m in (3, 6, 9, 12)], None
    if anchor == "fiscal_quarter_end":
        yes = _year_ends(entity, y0, y1 + 1)
        if yes is None:
            return [], "year_end needed"
        out = []
        for e in yes:
            for back in (9, 6, 3):                    # Q1-Q3 only (no 10-Q for Q4)
                q = D.add_months(e, -back, "same_or_last")
                out.append((D.add_months(q, -3, "same_or_last") + datetime.timedelta(days=1), q, q.year))
        return out, None
    return [], "unsupported anchor %s" % anchor


def due_date(ob, period_end, ref_year, entity):
    due = ob["due"]
    r = due["rule"]
    if r == "offset":
        d = D.offset(period_end, due, entity)
    elif r == "fixed":
        d = D.fixed(due, ref_year)
    elif r == "tax_month_day":
        d = datetime.date(period_end.year, period_end.month, due["day"])
    else:
        return None
    return D.roll(d, ob.get("business_day_roll"))


def calendar(entity, start, end, today=None):
    """Obligations with due dates in [start, end] for a validated entity (see jurisdictions.validate_entity)."""
    start, end = _d(start), _d(end)
    today = _d(today) if today else datetime.date.today()
    pack = J.resolve(entity["country"], entity.get("subdivision"))
    items, events, pending, needs = [], [], [], []
    for ob in pack["obligations"]:
        if not applies(ob, entity):
            continue
        base = {"obligation": ob["id"], "name": ob["name"], "authority": ob.get("authority"), "pack": ob.get("pack"),
                "status": ob["status"], "source": ob.get("source"), "penalty": ob.get("penalty"), "plugin": ob.get("plugin"),
                "automated": bool(ob.get("plugin")) and J.plugin_available(J.get(entity["country"]), ob.get("plugin")),
                "note": ob.get("note"), "conditional": ob.get("conditional")}
        if ob["status"] == "PENDING" or not ob.get("due"):
            pending.append(base); continue
        if ob["due"]["rule"] == "event":
            events.append(dict(base, event=ob["due"].get("event"))); continue
        anchors, missing = _anchors(ob, entity, start.year - 2, end.year + 1)
        if missing:
            needs.append(dict(base, needs=missing)); continue
        for ps, pe, ry in anchors:
            dd = due_date(ob, pe, ry, entity)
            if dd is None or dd < start or dd > end:
                continue
            it = dict(base, period_start=ps.isoformat() if ps else None, period_end=pe.isoformat(), due=dd.isoformat(),
                      key="%s:%s" % (ob["id"], pe.isoformat()), days_left=(dd - today).days,
                      reminders=[(dd - datetime.timedelta(days=n)).isoformat() for n in REMINDER_DAYS])
            items.append(it)
    items.sort(key=lambda x: (x["due"], x["obligation"]))
    return {"entity": {k: entity.get(k) for k in ("country", "subdivision", "legal_form", "size_tier", "listed")},
            "layers": pack["layers"], "from": start.isoformat(), "to": end.isoformat(), "items": items,
            "event_driven": events, "pending": pending, "needs_data": needs,
            "note": "Due dates come from the pack rules; weekends roll only where the pack cites a rule. Bank holidays are not modelled."}


def quarters(entity, year):
    """Q1-Q4 view of the calendar year (filings and updates per quarter)."""
    cal = calendar(entity, "%d-01-01" % year, "%d-12-31" % year)
    out = {"Q1": [], "Q2": [], "Q3": [], "Q4": []}
    for it in cal["items"]:
        q = (int(it["due"][5:7]) - 1) // 3 + 1
        out["Q%d" % q].append(it)
    return {"year": year, "quarters": out, "pending": cal["pending"], "needs_data": cal["needs_data"]}
