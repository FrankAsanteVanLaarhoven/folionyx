"""API routes for phases 13 and 15: entity (jurisdiction), compliance calendar, risk, reminders, penalties, refunds,
VAT registration, company secretary and the tax-savings optimiser. Called from api._get / api._post.
Every state change records who, goes to the audit log, and nothing is sent or filed from here.
"""
import datetime
import json
import os

from . import approvals, cosec
from . import db as _db
from . import jurisdictions as J
from .compliance import monitor, obligations, optimiser, penalties, refunds, store, vatreg


class _E(Exception):
    pass


def _err(code, msg):
    from .api import ApiError
    return ApiError(code, msg)


def entity_of(ctx):
    e = ctx.meta.get("entity")
    if not e:
        raise _err(409, "Set the client's country, legal form and year end first (Client profile → Jurisdiction).")
    out = J.validate_entity(e)
    out["tracking_from"] = e.get("tracking_from") or (ctx.meta.get("created") or "")[:10] or None
    return out


def save_entity(ctx, led, raw, who):
    try:
        e = J.validate_entity(raw)
    except J.PackError as ex:
        raise _err(400, str(ex))
    old = ctx.meta.get("entity")
    ctx.meta["entity"] = e
    path = os.path.join(ctx.dir, "CLIENT.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(ctx.meta, f, indent=2)
    os.replace(path + ".tmp", path)
    if led is not None:
        _db.audit(led.conn, who, "entity_set", "client", ctx.slug, {"old": old, "new": e})
    return e


def overview(archive, today=None):
    """Portfolio view: every client with a jurisdiction - overall risk, overdue and next obligations, VAT registration
    status for unregistered UK clients. Read-only."""
    from .db import db_path
    from .ledger import Ledger
    today = today or _today()
    out = []
    for slug in sorted(os.listdir(archive)) if os.path.isdir(archive) else []:
        p = os.path.join(archive, slug, "CLIENT.json")
        if slug.startswith("_") or not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as f:
            meta = json.load(f)
        row = {"slug": slug, "name": meta.get("name", slug), "demo": bool(meta.get("demo"))}
        e = meta.get("entity")
        if not e:
            out.append(dict(row, status="no jurisdiction set")); continue
        try:
            ent = J.validate_entity(e)
        except J.PackError as ex:
            out.append(dict(row, status="invalid jurisdiction: %s" % ex)); continue
        ent["tracking_from"] = e.get("tracking_from") or (meta.get("created") or "")[:10] or None
        row.update(country=ent["country"], subdivision=ent.get("subdivision"), legal_form=ent["legal_form_name"], size_tier=ent["size_tier"])
        led = Ledger(os.path.join(archive, slug)) if os.path.exists(db_path(os.path.join(archive, slug))) else None
        try:
            r = monitor.assess(led.conn if led else None, ent, today, 90)
            open_items = [i for i in r["items"] if not i["done"]]
            row.update(status="ok", risk=r["overall"], band=r["band"], overdue=sum(1 for i in open_items if i.get("overdue")),
                       next=[{"due": i["due"], "name": i["name"]} for i in sorted(open_items, key=lambda x: x["due"]) if not i.get("overdue")][:3],
                       needs_data=[n["name"] for n in r["needs_data"]], pending=len(r["pending"]))
            if led and ent["country"] == "GB" and not ent["flags"].get("vat_registered"):
                v = vatreg.uk_test(led, today)
                row["vat_registration"] = {k: v.get(k) for k in ("result", "register_by", "effective_date", "current_rolling_12_pence")}
        finally:
            if led:
                led.close()
        out.append(row)
    out.sort(key=lambda x: -(x.get("risk") or -1))
    return {"today": today, "clients": out}


def _today():
    return datetime.date.today().isoformat()


def _qv(q, k, default=None):
    v = q.get(k)
    if isinstance(v, list):
        v = v[0] if v else None
    return default if v in (None, "") else v


def get(ctx, led, sub, q):
    if sub == "entity":
        e = ctx.meta.get("entity")
        return 200, {"entity": J.validate_entity(e) if e else None, "summary": J.summary(e["country"]) if e else None}
    if sub == "compliance/calendar":
        e = entity_of(ctx)
        t = datetime.date.today()
        cal = obligations.calendar(e, _qv(q, "from", t.isoformat()), _qv(q, "to", (t + datetime.timedelta(days=365)).isoformat()))
        done = store.done_map(led.conn)
        for it in cal["items"]:
            it["done"] = done.get(it["key"])
        return 200, cal
    if sub == "compliance/quarters":
        return 200, obligations.quarters(entity_of(ctx), int(_qv(q, "year", datetime.date.today().year)))
    if sub == "compliance/risk":
        return 200, monitor.assess(led.conn, entity_of(ctx), _qv(q, "today", _today()), int(_qv(q, "horizon", 120)))
    if sub == "compliance/outbox":
        return 200, {"outbox": store.outbox(led.conn)}
    if sub == "compliance/penalty-rules":
        return 200, {"rules": [{"id": k, "description": v["doc"], "source": v["source"], "status": v["status"], "currency": v["currency"]} for k, v in penalties.RULES.items()]}
    if sub == "refunds":
        return 200, refunds.list_all(led.conn)
    if sub == "refunds/suggest":
        return 200, {"suggestions": refunds.suggest(led, _qv(q, "today"))}
    if sub == "vatreg/uk":
        exp = _qv(q, "expected_next_30_days")
        e = ctx.meta.get("entity") or {}
        return 200, vatreg.uk_test(led, _qv(q, "as_of", _today()), expected_next_30_days_gbp=float(exp) if exp else None,
                                   registered=bool((e.get("flags") or {}).get("vat_registered")))
    if sub == "cosec/registers":
        return 200, cosec.registers(led.conn)
    if sub == "cosec/checks":
        return 200, cosec.checks(led.conn, _qv(q, "today"))
    if sub == "tax/reliefs":
        return 200, optimiser.review(entity_of(ctx), {})
    return None


def _who(d):
    w = (d.get("who") or "").strip()
    if not w:
        raise _err(400, "Enter your name (who is doing this) - it is recorded in the audit trail.")
    return w


def post(ctx, led, sub, d):
    try:
        return _post(ctx, led, sub, d)
    except (ValueError, cosec.CosecError, J.PackError) as ex:
        from .api import ApiError
        if isinstance(ex, ApiError):
            raise
        raise _err(400, str(ex))


def _post(ctx, led, sub, d):
    c = led.conn
    if sub == "entity":
        return 200, {"entity": save_entity(ctx, led, d.get("entity") or {}, _who(d))}
    if sub == "compliance/mark":
        return 200, store.mark(c, d["key"], d["obligation"], d["period_end"], d.get("due"), d.get("status", "done"), d.get("done_on") or _today(),
                               _who(d), d.get("evidence"), d.get("approval_ref") or None)
    if sub == "compliance/reminders/build":
        return 200, monitor.build_reminders(c, entity_of(ctx), ctx.meta.get("name", ctx.slug), d.get("today") or _today(), _who(d))
    if sub == "compliance/reminders/request-approval":
        who = _who(d)
        r = c.execute("SELECT * FROM reminder_outbox WHERE id=?", (int(d["id"]),)).fetchone()
        if not r:
            raise _err(404, "No such reminder")
        a = approvals.request(led, "Client reminder (outgoing message)", r["subject"], json.dumps(dict(r), indent=2), who)
        monitor.set_reminder_status(c, r["id"], "approval_requested", who, a["approval_ref"])
        return 201, a
    if sub == "compliance/reminders/status":
        return 200, monitor.set_reminder_status(c, int(d["id"]), d["status"], _who(d), d.get("approval_ref") or None)
    if sub == "compliance/penalty":
        args = {k: v for k, v in (d.get("inputs") or {}).items() if v not in (None, "")}
        return 200, penalties.estimate(d.get("rule"), **args)
    if sub == "refunds":
        return 201, refunds.add(c, d.get("kind"), d.get("amount"), d.get("basis"), _who(d), d.get("period"), d.get("source"), d.get("currency", "GBP"), d.get("notes"))
    if sub == "refunds/request-approval":
        who = _who(d)
        r = refunds.get(c, int(d["id"]))
        a = approvals.request(led, "Refund claim", "%s %s" % (r["kind"], r.get("period") or ""), json.dumps(r, indent=2), who, amount=r.get("amount"))
        return 201, a
    if sub == "refunds/move":
        return 200, refunds.move(c, int(d["id"]), d["status"], _who(d), d.get("on"), d.get("approval_ref") or None, d.get("reference"), d.get("received_amount"))
    if sub == "vatreg/ca":
        return 200, vatreg.ca_test(d.get("quarters") or [])
    if sub == "vatreg/us":
        return 200, {"states": vatreg.us_nexus(d.get("sales_by_state") or {})}
    if sub == "vatreg/request-approval":
        who = _who(d)
        res = vatreg.uk_test(led, d.get("as_of") or _today())
        if res.get("result") != "must register":
            raise _err(400, "The ledger does not show a registration requirement (%s)" % res.get("result"))
        return 201, approvals.request(led, "VAT registration application", "VAT registration - effective %s" % res["effective_date"], json.dumps(res, indent=2), who)
    if sub == "cosec/add":
        return 201, cosec.add(c, d.get("register"), d.get("entry") or {}, _who(d), d.get("source_document"))
    if sub == "cosec/cease":
        return 200, cosec.cease(c, d.get("register"), int(d["id"]), d.get("on"), _who(d), d.get("source_document"))
    if sub == "cosec/idv":
        return 200, cosec.verify_identity(c, d.get("register"), int(d["id"]), d.get("on") or _today(), _who(d))
    name = led.settings().get("company_name") or ctx.meta.get("name", ctx.slug)
    if sub == "cosec/minutes":
        return 201, cosec.board_minutes(c, ctx.dir, name, d.get("minutes") or {}, _who(d))
    if sub == "cosec/resolution":
        return 201, cosec.written_resolution(c, ctx.dir, name, d.get("resolution") or {}, _who(d))
    if sub == "cosec/agm":
        return 201, cosec.agm_notice(c, ctx.dir, name, entity_of(ctx), d.get("agm") or {}, _who(d))
    if sub == "tax/review":
        return 200, optimiser.review(entity_of(ctx), d.get("facts") or {}, d.get("fy"))
    if sub == "tax/recommend":
        return 201, optimiser.recommend(led, entity_of(ctx), d.get("relief"), d.get("facts") or {}, _who(d), d.get("fy"))
    return None
