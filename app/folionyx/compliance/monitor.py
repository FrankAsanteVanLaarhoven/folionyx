"""Penalty avoidance: risk scoring and escalating reminders (T-30, T-14, T-7, T-1).

Risk score (0-100) is Folionyx's own heuristic, not an official measure (overall = highest open score + 10% of the next four):
  days to due: overdue 100, <=1 90, <=7 70, <=14 50, <=30 30, otherwise 10
  +10 if the rule is not CONFIRMED/STATUTORY, +10 if no automated filing route, +5 per past late filing (max +20);
  conditional obligations (e.g. an EPS only in some months) are capped at 40; nothing due before tracking started counts.
Reminders are drafts in an outbox. Nothing is emailed: sending needs an approval and is done by a person.
"""
import datetime
import json

from .. import db as _db
from . import obligations as O
from . import store

OFFSETS = O.REMINDER_DAYS


def score(item, late_history=0):
    if item.get("done"):
        return 0
    d = item["days_left"]
    s = 100 if d < 0 else 90 if d <= 1 else 70 if d <= 7 else 50 if d <= 14 else 30 if d <= 30 else 10
    if item.get("status") not in ("CONFIRMED", "STATUTORY"):
        s += 10
    if not item.get("automated"):
        s += 10
    s += min(5 * late_history, 20)
    if item.get("conditional"):
        s = min(s, 40)
    return min(s, 100)


def band(s):
    return "critical" if s >= 90 else "high" if s >= 70 else "medium" if s >= 40 else "low"


def assess(conn, entity, today, horizon_days=120):
    today = O._d(today)
    cal = O.calendar(entity, today - datetime.timedelta(days=60), today + datetime.timedelta(days=horizon_days), today)
    done = store.done_map(conn) if conn is not None else {}
    hist = store.late_count(conn) if conn is not None else 0
    since = entity.get("tracking_from")
    items = []
    for it in cal["items"]:
        if since and it["due"] < since:
            continue
        d = done.get(it["key"])
        it = dict(it, done=bool(d), done_record=d)
        if it["days_left"] < 0 and not d:
            it["overdue"] = True
        elif it["days_left"] < 0:
            continue                       # past and done - history only
        it["risk"] = score(it, hist)
        it["risk_band"] = band(it["risk"])
        if not it["done"]:
            it["penalty_estimate"] = penalty_exposure(it, today)
        items.append(it)
    open_scores = sorted((i["risk"] for i in items if not i["done"]), reverse=True)
    overall = min(100, int(open_scores[0] + 0.1 * sum(open_scores[1:5]))) if open_scores else 0
    return {"today": today.isoformat(), "overall": overall, "band": band(overall), "late_history": hist, "items": items,
            "needs_data": cal["needs_data"], "pending": cal["pending"], "event_driven": cal["event_driven"],
            "tracking_from": since, "method": __doc__.strip().splitlines()[2:6]}


def penalty_exposure(item, today):
    """Published-scale penalty if filed today (overdue) or one day late (upcoming). None if the rule needs figures
    Folionyx does not have (e.g. tax due, employees) or the pack has no penalty rule."""
    from . import penalties
    rid = item.get("penalty")
    if not rid or rid not in penalties.RULES:
        return None
    due = O._d(item["due"])
    when = today if today > due else due + datetime.timedelta(days=1)
    try:
        r = penalties.estimate(rid, due=due, filed=when)
    except TypeError:
        return None
    if r.get("amount") in (None, "0.00"):
        return None
    return {"rule": rid, "if_filed": when.isoformat(), "amount": r["amount"], "currency": r["currency"], "source": r["source"],
            "basis": "overdue - if filed today" if today > due else "if filed one day late"}


def recipients(conn, client_name):
    """The client plus every serving director from the statutory register (addresses only if recorded)."""
    out = [{"role": "client", "name": client_name, "email": None}]
    try:
        for r in conn.execute("SELECT name, email FROM cosec_directors WHERE resigned IS NULL"):
            out.append({"role": "director", "name": r["name"], "email": r["email"]})
    except Exception:
        pass
    return out


def build_reminders(conn, entity, client_name, today, who):
    """Create draft reminders whose T-n date has arrived for open obligations. Idempotent."""
    if not (who or "").strip():
        raise ValueError("Record who is generating reminders")
    store.ensure(conn)
    today = O._d(today)
    res = assess(conn, entity, today, horizon_days=31)
    made = []
    for it in res["items"]:
        if it["done"] or it["days_left"] < 0:
            continue
        due = O._d(it["due"])
        for n in OFFSETS:
            on = due - datetime.timedelta(days=n)
            if on > today:
                continue
            if n != min([x for x in OFFSETS if due - datetime.timedelta(days=x) <= today]):
                continue                    # only the most urgent reminder that has arrived
            rc = recipients(conn, client_name)
            subj = "%s: %s due %s (%d day%s left)" % (client_name, it["name"], it["due"], it["days_left"], "" if it["days_left"] == 1 else "s")
            body = ("This is a reminder that %s for the period ending %s is due on %s.\n\n"
                    "Authority: %s. Rule status: %s (source %s).\n"
                    "Please send any missing information so it can be prepared and approved in time. Nothing is filed without your approval.\n"
                    % (it["name"], it["period_end"], it["due"], it.get("authority"), it.get("status"), it.get("source")))
            cur = conn.execute("INSERT OR IGNORE INTO reminder_outbox(key,obligation,due,offset_days,remind_on,recipients,subject,body,created_at,created_by)"
                               " VALUES (?,?,?,?,?,?,?,?,?,?)", (it["key"], it["obligation"], it["due"], n, on.isoformat(), json.dumps(rc), subj, body, _db.now(), who))
            if cur.rowcount:
                made.append({"key": it["key"], "offset_days": n, "subject": subj})
    if made:
        _db.audit(conn, who, "reminders_drafted", "reminder_outbox", None, {"count": len(made)})
    return {"drafted": made, "outbox": store.outbox(conn),
            "note": "Drafts only. Approve and send them yourself; Folionyx does not email clients or directors."}


def set_reminder_status(conn, rid, status, who, approval_ref=None):
    if status not in ("approval_requested", "sent_manually", "cancelled"):
        raise ValueError("bad status")
    if not (who or "").strip():
        raise ValueError("Record who is doing this")
    r = conn.execute("SELECT * FROM reminder_outbox WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ValueError("No such reminder")
    if status == "sent_manually":
        ref = approval_ref or r["approval_ref"]
        a = conn.execute("SELECT decision FROM approvals WHERE approval_ref=?", (ref,)).fetchone() if ref else None
        if not a or a["decision"] != "approved":
            raise ValueError("A reminder can be marked sent only after its approval (Client reminder (outgoing message)) is approved")
    conn.execute("UPDATE reminder_outbox SET status=?, approval_ref=COALESCE(?, approval_ref) WHERE id=?", (status, approval_ref, rid))
    _db.audit(conn, who, "reminder_" + status, "reminder_outbox", str(rid), {"approval_ref": approval_ref})
    return dict(conn.execute("SELECT * FROM reminder_outbox WHERE id=?", (rid,)).fetchone())
