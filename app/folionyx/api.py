"""HTTP API for the Folionyx engine, mounted by app/server.py.

GET  /api/engine/status                     what is configured (booleans only - never credential values)
GET  /api/c/<slug>/...                      read books, reports, bank lines, approvals, payroll, iXBRL preview
POST /api/c/<slug>/...                      change books; every POST needs {"confirm": true} and the server's CSRF checks
POST /api/demo                              create the DEMO (example data) client
GET  /oauth/hmrc/callback                   HMRC OAuth 2.0 redirect (register http://localhost:8080/oauth/hmrc/callback)

Nothing is ever sent to HMRC or Companies House without an approved approval record for the exact bytes
(approvals.require_approved). There is no code path that submits automatically.
"""
import datetime
import json
import os
import re
from urllib.parse import quote

from . import __version__, approvals, bank, cis_ledger, companies_house as ch, ct, demo, importers, ixbrl, openbanking, payroll, reports
from .db import db_path
from .hmrc import api as hmrc_api, cis, credentials_present, ct600, env as hmrc_env, eyu, fraud, oauth, p11d, rti
from .ledger import COA_FILES, VAT_CODES, Ledger, LedgerError
from .money import fmt as _fmt, to_pence
from .transport import UrllibTransport

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
TRANSPORT = None   # tests replace this with a MockTransport


class ApiError(Exception):
    def __init__(self, code, msg):
        self.code, self.msg = code, msg
        super().__init__(msg)


def _transport():
    return TRANSPORT or UrllibTransport()


def _q(q, k, default=None):
    v = q.get(k)
    if isinstance(v, list):
        v = v[0] if v else None
    return v if v not in (None, "") else default



def _pence(v):
    """Amounts arrive from the UI in pounds ('1,234.56')."""
    return to_pence(str(v)) if v not in (None, "") else 0


def _gbp(p):
    return "£" + _fmt(p)


P11D_MONEY = {"cost", "made_good", "cash_equivalent", "amount", "tax", "gross", "taxable", "list_price", "accessories",
              "capital_contribution", "private_use_payment", "fuel_cash_equivalent", "initial", "final", "max", "interest_paid",
              "excess", "annual_value", "tax_paid"}


def _p11d_pence(o):
    if isinstance(o, list):
        return [_p11d_pence(x) for x in o]
    if isinstance(o, dict):
        return {k: (_pence(v) if k in P11D_MONEY and not isinstance(v, (dict, list)) else _p11d_pence(v)) for k, v in o.items()}
    return o

def _today():
    return datetime.date.today().isoformat()


def _lxml():
    try:
        import lxml  # noqa: F401
        return True
    except ImportError:
        return False


def engine_status():
    import shutil
    return {
        "version": __version__,
        "hmrc": {"environment": hmrc_env()[0], "client_credentials_present": credentials_present(),
                 "rti_credentials_present": rti.credentials_present(), "ct600_credentials_present": ct600.credentials_present(),
                 "ct600_test_in_live": os.environ.get("HMRC_CT_TEST_IN_LIVE") == "1",
                 "ct_comp_taxonomies": [m["taxonomy"] for m in ct600.taxonomies()],
                 "exb_schemas": ["%d-%02d" % (y - 1, y % 100) for y in sorted(p11d.SCHEMAS)],
                 "redirect_uri": os.environ.get("HMRC_REDIRECT_URI") or "http://localhost:<port>/oauth/hmrc/callback",
                 "redirect_uri_default": "http://localhost:8080/oauth/hmrc/callback"},
        "companies_house": ch.status(),
        "open_banking": openbanking.status(),
        "optional": {"lxml_xsd_validation": _lxml(), "arelle": bool(os.environ.get("FOLIONYX_ARELLE") or shutil.which("arelleCmdLine"))},
        "vat_codes": VAT_CODES, "charts": list(COA_FILES),
    }


class Ctx:
    def __init__(self, archive, slug, port):
        if not SLUG_RE.match(slug or ""):
            raise ApiError(400, "Invalid client")
        self.dir = os.path.join(archive, slug)
        if not os.path.isdir(self.dir):
            raise ApiError(404, "No client folder archive/%s" % slug)
        self.slug, self.port = slug, port
        meta = os.path.join(self.dir, "CLIENT.json")
        self.meta = {}
        if os.path.isfile(meta):
            with open(meta, encoding="utf-8") as f:
                self.meta = json.load(f)

    def ledger(self, create=False):
        if not create and not os.path.exists(db_path(self.dir)):
            raise ApiError(409, "The books are not set up for this client yet. Use Ledger → Set up books.")
        return Ledger(self.dir, create=create)


def _who(d):
    w = (d.get("who") or "").strip()
    if not w:
        raise ApiError(400, "Enter your name (who is doing this) - it is recorded in the audit trail.")
    return w


def _client_key(ctx):
    return ctx.slug


def _fraud_headers(ctx, d):
    """Fraud prevention headers. User ID and Gov-Client-Multi-Factor come only from the signed-in session that
    server.py attaches as d["_auth"] (TOTP / recovery-code facts); anything the browser sends about MFA is ignored."""
    ci = d.get("client_info") or {}
    ident = d.get("_auth") or {}
    return fraud.build(os.path.join(os.path.dirname(os.path.dirname(ctx.dir)), "app", "data"),
                       ident.get("username") or d.get("who") or "", ci.get("screen"), ci.get("window"), ident.get("mfa") or None)


def _hmrc_client(ctx, d):
    headers = _fraud_headers(ctx, d)
    return hmrc_api.Client(lambda scope: oauth.access_token(_client_key(ctx), scope, _transport()), headers, _transport(),
                           d.get("test_scenario"))


def _company(led, ctx):
    st = led.settings()
    return {"number": st.get("company_number") or "", "name": st.get("company_name") or ctx.meta.get("name", ""),
            "paye_ref": st.get("paye_ref") or "", "accounts_office_ref": st.get("accounts_office_ref") or ""}


def _packs(path):
    from . import jurisdictions as J
    if path in ("/api/packs", "/api/packs/"):
        return 200, {"countries": [J.summary(c) for c in J.countries()], "codes": J.codes(), "tiers": list(J.TIERS),
                     "group_roles": list(J.GROUP_ROLES), "flags": list(J.FLAGS)}
    code = path[len("/api/packs/"):]
    if code == "_roadmap":
        return 200, J.roadmap()
    if code == "_sources":
        return 200, J.sources()
    m = re.match(r"^([A-Z]{2}(?:-[A-Z0-9]{1,3})?|EU)(/resolved)?$", code)
    if not m:
        raise ApiError(404, "Not found")
    try:
        if m.group(2):
            c, _, sub = m.group(1).partition("-")
            return 200, J.resolve(c, m.group(1) if sub else None)
        return 200, J.get(m.group(1))
    except J.PackError as e:
        raise ApiError(404, str(e))


# ---------------------------------------------------------------- GET
def get(archive, path, q, port):
    if path == "/api/engine/status":
        return 200, engine_status()
    if path.startswith("/api/packs"):
        return _packs(path)
    if path.startswith("/api/news"):
        from . import news
        return news.api_get(archive, path, q)
    if path == "/api/compliance/overview":
        from . import global_api
        return 200, global_api.overview(archive, _q(q, "today"))
    m = re.match(r"^/api/c/([^/]+)/(.+)$", path)
    if not m:
        raise ApiError(404, "Not found")
    ctx = Ctx(archive, m.group(1), port)
    sub = m.group(2)
    if sub == "entity" and not os.path.exists(db_path(ctx.dir)):
        from . import global_api
        return global_api.get(ctx, None, sub, q)
    if sub == "books":
        if not os.path.exists(db_path(ctx.dir)):
            return 200, {"initialised": False, "client": ctx.meta, "charts": list(COA_FILES)}
        led = ctx.ledger()
        try:
            return 200, {"initialised": led.is_initialised(), "client": ctx.meta, "settings": led.settings(), "periods": led.periods(),
                         "counts": {t: led.conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
                                    for t in ("accounts", "contacts", "journals", "invoices", "bank_lines", "employees", "approvals")}}
        finally:
            led.close()
    led = ctx.ledger()
    try:
        return _get(ctx, led, sub, q)
    finally:
        led.close()


def _get(ctx, led, sub, q):
    today = _today()
    if sub == "accounts":
        return 200, led.accounts()
    if sub == "contacts":
        return 200, led.contacts(_q(q, "kind"))
    if sub == "journals":
        return 200, led.journals(int(_q(q, "limit", 200)), int(_q(q, "offset", 0)))
    m = re.match(r"^journal/(\d+)$", sub)
    if m:
        j = led.journal(int(m.group(1)))
        return (200, j) if j else (404, {"error": "No such journal"})
    if sub == "invoices":
        return 200, led.invoices(_q(q, "kind"), _q(q, "open") == "1")
    m = re.match(r"^invoice/(\d+)$", sub)
    if m:
        i = led.invoice(int(m.group(1)))
        return (200, i) if i else (404, {"error": "No such invoice"})
    if sub == "periods":
        return 200, led.periods()
    if sub == "audit":
        return 200, led.audit_log(int(_q(q, "limit", 200)))
    if sub == "verify":
        return 200, led.verify_chain()
    fy = led.settings().get("fy_start", today[:4] + "-01-01")
    if sub == "reports/tb":
        return 200, reports.trial_balance(led, _q(q, "as_of", today))
    if sub == "reports/pl":
        return 200, reports.profit_and_loss(led, _q(q, "from", fy), _q(q, "to", today))
    if sub == "reports/bs":
        return 200, reports.balance_sheet(led, _q(q, "as_of", today))
    if sub == "reports/gl":
        r = reports.general_ledger(led, _q(q, "code", "1200"), _q(q, "from", fy), _q(q, "to", today))
        return (200, r) if r else (404, {"error": "No such account"})
    if sub == "reports/aged":
        return 200, reports.aged(led, _q(q, "kind", "debtors"), _q(q, "as_of", today))
    if sub == "reports/vat":
        vr = reports.vat_return(led, _q(q, "from", fy), _q(q, "to", today))
        vr["hmrc_body_preview"] = reports.hmrc_vat_body(vr, _q(q, "period_key", "#001"))
        return 200, vr
    if sub == "reports/ct":
        return 200, ct.compute(led, _q(q, "from", fy), _q(q, "to", today), float(_q(q, "capital_allowances", 0)),
                               int(_q(q, "associates", 0)), float(_q(q, "exempt_distributions", 0)), float(_q(q, "losses_bf", 0)))
    if sub == "bank/accounts":
        return 200, [a for a in led.accounts() if a["is_bank"]]
    if sub == "bank/lines":
        return 200, bank.bank_lines(led, _q(q, "account", "1200"), _q(q, "status"))
    if sub == "bank/suggestions":
        return 200, bank.suggestions(led, int(_q(q, "line", 0)))
    if sub == "bank/rules":
        return 200, bank.rules(led)
    if sub == "bank/rec":
        sb = _q(q, "statement_balance")
        from .money import to_pence
        return 200, bank.reconciliation(led, _q(q, "account", "1200"), _q(q, "as_of", today), to_pence(sb) if sb else None)
    if sub == "approvals":
        return 200, approvals.list_all(led)
    m = re.match(r"^approvals/([A-Z0-9-]+)/payload$", sub)
    if m:
        r = approvals.get(led, m.group(1))
        if not r:
            return 404, {"error": "No such approval"}
        data = approvals.payload(led, m.group(1))
        return 200, {"approval": r, "payload": data.decode("utf-8", "replace")[:400000]}
    if sub == "payroll/employees":
        return 200, payroll.employees(led)
    if sub == "payroll/runs":
        return 200, payroll.pay_runs(led)
    m = re.match(r"^payroll/run/(\d+)$", sub)
    if m:
        r = payroll.pay_run(led, int(m.group(1)))
        return (200, r) if r else (404, {"error": "No such pay run"})
    m = re.match(r"^payroll/payslip/(\d+)/(\d+)$", sub)
    if m:
        r = payroll.pay_run(led, int(m.group(1)))
        slip = next((s for s in (r or {}).get("payslips", []) if s["employee_id"] == int(m.group(2))), None)
        if not slip:
            return 404, {"error": "No such payslip"}
        return 200, ("html", payroll.payslip_html(_company(led, ctx), slip))
    if sub == "ixbrl/preview":
        x = _ixbrl(ctx, led, q)
        return 200, ("html", x)
    if sub == "hmrc/status":
        return 200, {"environment": hmrc_env()[0], "credentials_present": credentials_present(), "connected_scopes": oauth.connected(_client_key(ctx))}
    from . import global_api
    r = global_api.get(ctx, led, sub, q)
    if r is not None:
        return r
    raise ApiError(404, "Not found")


def _ixbrl(ctx, led, q):
    fy = led.settings().get("fy_start", _today()[:4] + "-01-01")
    pf, pt = _q(q, "from", fy), _q(q, "to", _today())
    st = led.settings()
    info = {"directors": [x.strip() for x in (_q(q, "directors") or st.get("directors") or "").split(",") if x.strip()],
            "approval_date": _q(q, "approval_date"), "average_employees": _q(q, "average_employees"),
            "principal_activity": _q(q, "principal_activity"), "include_pl": _q(q, "include_pl", "1") == "1"}
    if _q(q, "ct", "1") == "1":
        c = ct.compute(led, pf, pt, float(_q(q, "capital_allowances", 0)), int(_q(q, "associates", 0)))
        info["ct_note"] = ct.note_html(c)
    try:
        return ixbrl.generate(led, pf, pt, info)
    except ValueError as e:
        raise ApiError(400, str(e))


# ---------------------------------------------------------------- POST
def post(archive, path, d, port, template_dir=None):
    if d.get("confirm") is not True:
        raise ApiError(400, "Confirmation required.")
    if path == "/api/demo":
        return 201, demo.build(archive, template_dir)
    if path.startswith("/api/news"):
        from . import news
        return news.api_post(archive, path, d)
    m = re.match(r"^/api/c/([^/]+)/(.+)$", path)
    if not m:
        raise ApiError(404, "Not found")
    ctx = Ctx(archive, m.group(1), port)
    sub = m.group(2)
    if sub == "entity" and not os.path.exists(db_path(ctx.dir)):
        from . import global_api
        return 200, {"entity": global_api.save_entity(ctx, None, d.get("entity") or {}, _who(d))}
    if sub == "init":
        led = ctx.ledger(create=True)
        try:
            company = {k: v for k, v in (d.get("company") or {}).items() if k in (
                "company_name", "company_number", "vrn", "utr", "paye_ref", "accounts_office_ref", "directors", "principal_activity", "vat_scheme", "nino",
                "itsa_business_id")}
            company.setdefault("company_name", ctx.meta.get("name", ""))
            return 201, led.initialise(d.get("coa", "frs102"), d.get("fy_start"), _who(d), company)
        finally:
            led.close()
    led = ctx.ledger()
    try:
        return _post(ctx, led, sub, d)
    finally:
        led.close()


def _post(ctx, led, sub, d):
    if sub == "settings":
        allowed = {"company_name", "company_number", "vrn", "utr", "paye_ref", "accounts_office_ref", "directors", "principal_activity", "vat_scheme",
                   "nino", "itsa_business_id"}
        return 200, led.set_settings({k: v for k, v in (d.get("values") or {}).items() if k in allowed}, _who(d))
    if sub == "year/add":
        return 201, led.add_year(_who(d))
    if sub == "periods/lock":
        return 200, led.lock_period(int(d.get("period_id")), _who(d))
    if sub == "periods/unlock":
        return 200, led.unlock_period(int(d.get("period_id")), _who(d), d.get("reason"))
    if sub == "accounts":
        return 201, {"code": led.add_account(d.get("code"), d.get("name"), d.get("type"), d.get("statement_line"), _who(d),
                                             d.get("vat_default", "n/a"), bool(d.get("is_bank")))}
    if sub == "contacts":
        extra = {k: d.get(k) for k in ("email", "address", "vat_number", "company_number") if d.get(k)}
        return 201, {"id": led.add_contact(d.get("name"), d.get("kind", "customer"), _who(d), d.get("source_document"), **extra)}
    if sub == "journals":
        return 201, led.post_journal(d.get("date"), d.get("memo"), d.get("lines") or [], d.get("source_document"), _who(d),
                                     currency=d.get("currency") or "GBP", fx_rate=d.get("fx_rate"), reference=d.get("reference"))
    if sub == "journals/reverse":
        return 201, led.reverse_journal(int(d.get("id")), d.get("date") or _today(), _who(d), d.get("reason"))
    if sub == "invoices":
        return 201, led.create_invoice(d.get("kind"), int(d.get("contact_id") or 0), d.get("number"), d.get("date"), d.get("due_date"),
                                       d.get("lines") or [], d.get("source_document"), _who(d), bool(d.get("is_credit")), d.get("reference"),
                                       d.get("currency") or "GBP", d.get("fx_rate"))
    if sub == "payments":
        return 201, led.record_payment(int(d.get("invoice_id")), d.get("date"), d.get("amount"), d.get("bank_account", "1200"), _who(d),
                                       d.get("source_document"), d.get("reference"))
    if sub == "credits/allocate":
        return 201, led.allocate_credit(int(d.get("credit_id")), int(d.get("invoice_id")), d.get("amount"), _who(d))
    # bank
    if sub == "bank/import":
        rel = _save_upload(ctx, "03-bank-statements", d.get("filename"), d.get("text"))
        return 201, bank.import_statement(led, d.get("account", "1200"), d.get("filename"), d.get("text") or "", _who(d), rel, d.get("format"))
    if sub == "bank/match":
        a, line, who = d.get("action"), int(d.get("line_id") or 0), _who(d)
        if a == "existing":
            return 200, bank.match_existing(led, line, int(d.get("journal_id")), who)
        if a == "invoice":
            return 200, bank.match_invoice(led, line, int(d.get("invoice_id")), who)
        if a == "create":
            return 200, bank.create_from_line(led, line, d.get("account_code"), who, d.get("vat_code", "O"), d.get("contact_id"), d.get("memo"))
        if a == "rule":
            return 200, bank.apply_rule(led, line, int(d.get("rule_id")), who)
        if a == "ignore":
            return 200, bank.ignore_line(led, line, who, d.get("reason"))
        raise ApiError(400, "Unknown action")
    if sub == "bank/rules":
        return 201, bank.add_rule(led, d.get("name"), d.get("match_text"), d.get("account_code"), _who(d), d.get("direction", "any"),
                                  d.get("vat_code", "O"), d.get("contact_id"))
    # importers (Xero / QuickBooks -> Folionyx)
    if sub in ("import/preview", "import/commit"):
        kind, text = d.get("type"), d.get("text") or ""
        if kind not in ("coa", "contacts", "tb", "invoices"):
            raise ApiError(400, "type must be coa, contacts, tb or invoices")
        if sub == "import/preview":
            if kind == "coa":
                return 200, importers.coa_plan(led, text)
            if kind == "contacts":
                return 200, {"rows": importers.parse_contacts(text)[:500]}
            if kind == "tb":
                return 200, importers.tb_plan(led, text)
            return 200, {"invoices": importers.parse_invoices(text)[:500]}
        who = _who(d)
        rel = _save_upload(ctx, "00-intake/software-migration", d.get("filename") or ("import-%s.csv" % kind), text)
        if kind == "coa":
            return 201, importers.commit_coa(led, text, who, rel)
        if kind == "contacts":
            return 201, importers.commit_contacts(led, text, who, rel)
        if kind == "tb":
            return 201, importers.commit_tb(led, text, d.get("date"), who, rel)
        return 201, importers.commit_invoices(led, text, d.get("kind", "sales"), d.get("mode", "open_items"), who, rel,
                                              d.get("default_account"), d.get("conversion_date"))
    if sub == "vat/transfer":
        return 201, reports.post_vat_return_transfer(led, d.get("from"), d.get("to"), d.get("date") or d.get("to"), _who(d),
                                                     d.get("source_document") or "07-vat")
    # approvals
    if sub == "approvals/decide":
        ident = d.get("_auth") or {}
        rec = None
        if ident:
            rec = "%s (signed in as %s%s)" % (ident.get("display_name"), ident.get("username"),
                                              ", two-factor " + ident["mfa"][0]["type"] if ident.get("mfa") else ", no two-factor")
        return 200, approvals.decide(led, d.get("ref"), d.get("decision"), d.get("approver_name"), d.get("approver_role"),
                                     d.get("method", "Folionyx UI"), d.get("evidence_path"), d.get("conditions"), recorded_by=rec)
    # HMRC
    if sub == "hmrc/connect":
        scope = d.get("scope") or "read:vat write:vat"
        if scope not in ("read:vat write:vat", "read:vat", "read:self-assessment write:self-assessment"):
            raise ApiError(400, "Unsupported scope")
        try:
            url, _state = oauth.authorize_url(_client_key(ctx), scope, oauth.redirect_uri(ctx.port))
        except oauth.NotAuthorised as e:
            raise ApiError(400, str(e))
        return 200, {"authorize_url": url, "environment": hmrc_env()[0], "redirect_uri": oauth.redirect_uri(ctx.port)}
    if sub == "hmrc/fraud-check":
        h = _fraud_headers(ctx, d)
        shown = {k: (v if k not in ("Gov-Client-MAC-Addresses", "Gov-Client-Local-IPs") else "(present)" if v else "") for k, v in h.items()}
        out = {"headers": shown, "problems": fraud.problems(h)}
        if d.get("remote") and credentials_present() and hmrc_env()[0] == "sandbox":
            tok = oauth.application_token(_transport())
            hh = {"Accept": "application/vnd.hmrc.1.0+json", "Authorization": "Bearer " + tok}
            hh.update(h)
            r = _transport().request("GET", hmrc_env()[1]["api"] + "/test/fraud-prevention-headers/validate", hh)
            out["hmrc_validator"] = r.json() if r.body else {"status": r.status}
        return 200, out
    if sub == "hmrc/fraud-feedback":
        if hmrc_env()[0] != "sandbox":
            raise ApiError(400, "Fraud prevention header feedback is a sandbox-only HMRC test service.")
        api_name = d.get("api") or "vat-mtd"
        if not re.match(r"^[a-z0-9-]{2,60}$", api_name):
            raise ApiError(400, "Unknown API name")
        try:
            tok = oauth.application_token(_transport())
        except oauth.NotAuthorised as e:
            raise ApiError(401, str(e))
        r = _transport().request("GET", hmrc_env()[1]["api"] + "/test/fraud-prevention-headers/%s/validation-feedback?connectionMethod=%s" % (
            api_name, fraud.CONNECTION_METHOD), {"Accept": "application/vnd.hmrc.1.0+json", "Authorization": "Bearer " + tok})
        return 200, {"status": r.status, "feedback": r.json() if r.body else {}}
    if sub == "hmrc/vat/liabilities":
        vrn = d.get("vrn") or led.settings().get("vrn")
        return 200, _hmrc(lambda c: c.vat_liabilities(vrn, d.get("from"), d.get("to")), ctx, d)
    if sub == "hmrc/vat/payments":
        vrn = d.get("vrn") or led.settings().get("vrn")
        return 200, _hmrc(lambda c: c.vat_payments(vrn, d.get("from"), d.get("to")), ctx, d)
    if sub == "hmrc/vat/obligations":
        vrn = d.get("vrn") or led.settings().get("vrn")
        return 200, _hmrc(lambda c: c.vat_obligations(vrn, d.get("from"), d.get("to"), d.get("status")), ctx, d)
    if sub == "hmrc/vat/view":
        vrn = d.get("vrn") or led.settings().get("vrn")
        return 200, _hmrc(lambda c: c.vat_view(vrn, d.get("period_key")), ctx, d)
    if sub == "hmrc/vat/prepare":
        vr = reports.vat_return(led, d.get("from"), d.get("to"))
        body = reports.hmrc_vat_body(vr, d.get("period_key") or "")
        errs = hmrc_api.validate_vat_body(body)
        if errs:
            return 400, {"error": "; ".join(errs), "body": body}
        data = json.dumps(body, sort_keys=True, separators=(",", ":"))
        vrn = d.get("vrn") or led.settings().get("vrn") or ""
        appr = approvals.request(led, "HMRC VAT return", ("[SANDBOX - HMRC test environment, not a real return] " if hmrc_env()[0] == "sandbox" else "") + "VAT return %s to %s, period key %s, VRN %s - net %s %.2f" % (
            d.get("from"), d.get("to"), body["periodKey"], vrn, vr["position"], body["netVatDue"]), data, _who(d),
            "%s/%s" % (d.get("from"), d.get("to")), vr["boxes"]["netVatDue"])
        return 201, {"approval": appr, "body": body, "boxes": vr["boxes"], "declaration": (
            "When you submit this VAT information you are making a legal declaration that the information is true and complete. "
            "A false declaration can result in prosecution.")}
    if sub == "hmrc/vat/submit":
        ref = d.get("ref")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, "HMRC VAT return")
        vrn = d.get("vrn") or led.settings().get("vrn")
        res = _hmrc(lambda c: c.vat_submit(vrn, data), ctx, d)
        if res.get("error"):   # HMRC rejected it: the approval stays unused so the same approved return can be retried
            return 502, res
        approvals.mark_executed(led, ref, _who(d), (res.get("data") or {}).get("formBundleNumber") or res.get("correlation_id") or "", json.dumps(res))
        return 200, res
    if sub == "hmrc/itsa/obligations":
        return 200, _hmrc(lambda c: c.itsa_obligations(d.get("nino") or led.settings().get("nino"), d.get("type_of_business"), d.get("business_id"),
                                                       d.get("from"), d.get("to"), d.get("status")), ctx, d)
    if sub == "hmrc/itsa/prepare":
        body, unmapped = hmrc_api.itsa_cumulative_body(led, d.get("from"), d.get("to"))
        data = json.dumps(body, sort_keys=True, separators=(",", ":"))
        meta = {"nino": d.get("nino") or led.settings().get("nino"), "business_id": d.get("business_id") or led.settings().get("itsa_business_id"),
                "tax_year": d.get("tax_year")}
        appr = approvals.request(led, "HMRC ITSA cumulative update", "ITSA cumulative update %s %s to %s (%s)" % (
            meta["tax_year"], d.get("from"), d.get("to"), json.dumps(meta)), data, _who(d), "%s/%s" % (d.get("from"), d.get("to")))
        return 201, {"approval": appr, "body": body, "unmapped_accounts": unmapped}
    if sub == "hmrc/itsa/submit":
        ref = d.get("ref")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, "HMRC ITSA cumulative update")
        res = _hmrc(lambda c: c.itsa_cumulative_update(d.get("nino") or led.settings().get("nino"),
                                                       d.get("business_id") or led.settings().get("itsa_business_id"), d.get("tax_year"), data), ctx, d)
        if res.get("error"):
            return 502, res
        approvals.mark_executed(led, ref, _who(d), res.get("correlation_id") or "", json.dumps(res))
        return 200, res
    # RTI
    if sub in ("rti/fps", "rti/eps"):
        comp = _company(led, ctx)
        if sub == "rti/fps":
            run = payroll.pay_run(led, int(d.get("run_id") or 0))
            if not run:
                raise ApiError(404, "No such pay run")
            if run["tax_year"] not in rti.YEARS:
                raise ApiError(400, "RTI schemas for %s are not bundled yet (HMRC publishes them before April); the FPS for this run cannot be built." % run["tax_year"])
            x = rti.fps_xml(comp, run, {e["id"]: e for e in payroll.employees(led)}, final=bool(d.get("final")))
            item, desc, per = "HMRC RTI FPS", "FPS %s %s period %s" % (run["tax_year"], run["frequency"], run["period_no"]), str(run["period_no"])
        else:
            if d.get("tax_year", payroll.TAX_YEAR) not in rti.YEARS:
                raise ApiError(400, "RTI schemas for %s are not bundled yet; the EPS cannot be built." % d.get("tax_year"))
            recoverable = dict(d.get("recoverable") or {})
            if d.get("cis_suffered_from_ledger"):
                ty = d.get("tax_year", payroll.TAX_YEAR)
                tm = int(d.get("tax_month") or 1)
                y0 = int(ty[:4])
                me = datetime.date(y0 + (1 if tm >= 9 else 0), (tm + 3) % 12 + 1, 5).isoformat()
                ytd = cis_ledger.suffered_ytd(led, "%d-04-06" % y0, me)
                if ytd:
                    recoverable["CISDeductionsSuffered"] = "%.2f" % (ytd / 100)
            x = rti.eps_xml(comp, d.get("tax_year", payroll.TAX_YEAR), int(d.get("tax_month") or 1),
                            no_payment=tuple(d["no_payment"]) if d.get("no_payment") else None,
                            employment_allowance=d.get("employment_allowance"), recoverable=recoverable or None)
            item, desc, per = "HMRC RTI EPS", "EPS %s month %s" % (d.get("tax_year", payroll.TAX_YEAR), d.get("tax_month")), str(d.get("tax_month"))
        v = rti.validate(x)
        out = {"xml": x, "validation": v}
        if d.get("request_approval"):
            if not v["ok"]:
                return 400, {"error": "Fix validation errors before requesting approval", "validation": v}
            out["approval"] = approvals.request(led, item, desc, x, _who(d), per, ext="xml")
        return 200, out
    if sub == "payroll/eyu":
        ty = d.get("tax_year") or ""
        if not re.match(r"^\d{4}-\d{2}$", ty):
            raise ApiError(400, "Give tax_year like 2026-27")
        try:
            m = eyu.method_for(ty, final_fps_sent=d.get("final_fps_sent", True))
        except eyu.EYUError as e:
            raise ApiError(400, str(e))
        if d.get("method_only"):
            return 200, {"method": m, "unverified": eyu.UNVERIFIED}
        last = {}
        for r in led.conn.execute("SELECT p.employee_id, p.data, r.period_no, r.pay_date FROM payslips p JOIN pay_runs r ON r.id=p.pay_run_id "
                                  "WHERE r.tax_year=? ORDER BY r.pay_date, r.period_no", (ty,)):
            last[r["employee_id"]] = dict(json.loads(r["data"]), period=r["period_no"], pay_date=r["pay_date"])
        try:
            x, diff = eyu.correction_fps(_company(led, ctx), ty, last, {e["id"]: e for e in payroll.employees(led)}, d.get("corrections") or [],
                                         frequency=d.get("frequency") or "monthly", late_reason=d.get("late_reason"),
                                         test=hmrc_env()[0] != "production", final_fps_sent=d.get("final_fps_sent", True))
        except (eyu.EYUError, rti.RtiYearError, KeyError, ValueError) as e:
            raise ApiError(400, str(e))
        v = rti.validate(x)
        out = {"method": m, "diff": diff, "xml": x, "validation": v, "unverified": eyu.UNVERIFIED}
        if d.get("request_approval"):
            if not v["ok"]:
                return 400, dict(out, error="Fix validation errors before requesting approval")
            out["approval"] = approvals.request(led, "HMRC RTI FPS", "Year-end correction FPS %s: %d employee(s) - %s" % (
                ty, len(diff), json.dumps(diff)[:400]), x, _who(d), ty, ext="xml")
        return 200, out
    if sub == "cis/ledger/pay":
        try:
            res = cis_ledger.post_payment(led, int(d.get("invoice_id") or 0), d.get("date") or _today(), d.get("bank_account") or "1200",
                                          _pence(d.get("gross")), _pence(d.get("materials")), int(d.get("rate", 20)), _who(d),
                                          d.get("source_document"), d.get("verification_number"), d.get("utr"))
        except (cis.CISError, ValueError) as e:
            raise ApiError(400, str(e))
        return 201, res
    if sub == "cis/ledger/month":
        return 200, cis_ledger.month_summary(led, d.get("tax_month_end") or cis.tax_month(_today())[1], d.get("side") or "contractor")
    if sub == "cis/ledger/hmrc-payment":
        return 201, {"journal_id": cis_ledger.post_hmrc_payment(led, d.get("date") or _today(), _pence(d.get("amount")), d.get("bank_account") or "1200",
                                                                 _who(d), d.get("source_document"))}
    if sub == "cis/ledger/offset":
        return 201, {"journal_id": cis_ledger.offset_against_paye(led, d.get("date") or _today(), _pence(d.get("amount")), _who(d), d.get("source_document"))}
    if sub == "rti/submit":
        ref = d.get("ref")
        r = approvals.get(led, ref)
        if not r:
            raise ApiError(404, "No such approval")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, r["item_type"] if r["item_type"] in ("HMRC RTI FPS", "HMRC RTI EPS") else "HMRC RTI FPS")
        try:
            res = rti.submit(data.decode("utf-8"), _transport())
        except rti.RtiError as e:
            raise ApiError(400, str(e))
        if res["status"] >= 400:
            return 502, dict(res, error="HMRC Transaction Engine returned HTTP %s" % res["status"])
        approvals.mark_executed(led, ref, _who(d), "TE HTTP %s" % res["status"], res["response"], ext="xml")
        return 200, res
    # CT600 (Corporation Tax return)
    if sub == "ct600/prepare":
        st = led.settings()
        fy = st.get("fy_start", _today()[:4] + "-01-01")
        pf, pt = d.get("from") or fy, d.get("to") or _today()
        try:
            c = ct.compute(led, pf, pt, float(d.get("capital_allowances") or 0), int(d.get("associates") or 0),
                           float(d.get("exempt_distributions") or 0), float(d.get("losses_bf") or 0))
            fig = ct600.figures(c)
            info = {"company_name": st.get("company_name") or ctx.meta.get("name", ""), "company_number": st.get("company_number") or "",
                    "utr": d.get("utr") or st.get("utr") or "", "declarant_name": d.get("declarant_name") or "",
                    "declarant_status": d.get("declarant_status") or "", "sender": d.get("sender") or "Company",
                    "trade": d.get("trade") or st.get("principal_activity") or "", "principal_activity": st.get("principal_activity")}
            comp = ct600.comp_ixbrl(c, info, fig)
            acc = _ixbrl(ctx, led, dict(d, ct="0", **{"from": pf, "to": pt}))
            xml = ct600.ct600_xml(c, info, acc, comp, test=hmrc_env()[0] != "production" or d.get("til"), til=bool(d.get("til")), fig=fig)
        except (ct600.CT600Error, ValueError, KeyError) as e:
            raise ApiError(400, str(e))
        v = ct600.validate(xml)
        out = {"validation": v, "computation_validation": ct600.comp_validate(comp, info["utr"], pt), "accounts_validation": ixbrl.validate(acc),
               "figures": json.loads(json.dumps(fig, default=str)), "computation_xhtml": comp, "xml_bytes": len(xml),
               "xml_preview": xml[:6000], "unverified": ct600.UNVERIFIED}
        if d.get("arelle"):
            out["computation_arelle"] = ct600.arelle_validate_comp(comp)
        if d.get("request_approval"):
            if not v["ok"] or not out["accounts_validation"]["ok"]:
                return 400, dict(out, error="Fix validation errors before requesting approval")
            out["approval"] = approvals.request(led, "HMRC CT600", "CT600 %s to %s, tax payable %s (%s)" % (
                pf, pt, fig["tax_payable"], "Test in Live" if d.get("til") else "ETS test service"), xml, _who(d), pt, ext="xml")
        return 200, out
    if sub == "ct600/submit":
        ref = d.get("ref")
        r = approvals.get(led, ref)
        if not r or r["item_type"] != "HMRC CT600":
            raise ApiError(404, "No such CT600 approval")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, "HMRC CT600")
        try:
            res = ct600.submit(data.decode("utf-8"), _transport())
        except ct600.CT600Error as e:
            raise ApiError(400, str(e))
        if res["status"] >= 400:
            return 502, dict(res, error="HMRC Transaction Engine returned HTTP %s" % res["status"])
        approvals.mark_executed(led, ref, _who(d), "TE %s HTTP %s" % (res["mode"], res["status"]), res["response"], ext="xml")
        return 200, res
    # CIS (Construction Industry Scheme)
    if sub in ("cis/cis300", "cis/verify"):
        st = led.settings()
        con = {"utr": d.get("utr") or st.get("utr"), "accounts_office_ref": d.get("accounts_office_ref") or st.get("accounts_office_ref"),
               "paye_ref": d.get("paye_ref") or st.get("paye_ref"), "name": st.get("company_name") or ctx.meta.get("name", "")}
        test = hmrc_env()[0] != "production"
        try:
            if sub == "cis/cis300":
                pe = d.get("period_end") or cis.tax_month(_today())[1]
                if d.get("from_ledger"):
                    extra_by = {(x.get("trading_name") or x.get("name")): x for x in d.get("subcontractors") or []}
                    subs = []
                    for r in cis_ledger.month_summary(led, pe, "contractor")["rows"]:
                        base = dict(extra_by.get(r["contact"]) or {}, trading_name=r["contact"])
                        base.update({"utr": r["utr"] or base.get("utr"), "rate": r["rate"], "gross": r["gross"], "materials": r["materials"]})
                        if r["verification_number"]:
                            base["verification_number"] = r["verification_number"]
                        subs.append(base)
                else:
                    subs = [dict(x, gross=_pence(x.get("gross")), materials=_pence(x.get("materials"))) for x in d.get("subcontractors") or []]
                xml = cis.cis300_xml(con, pe, subs, d.get("declarations") or {}, nil=bool(d.get("nil")), test=test,
                                     sender=d.get("sender") or "Company")
                rows = [dict(x, deducted=cis.deduction(x["gross"], x["materials"], int(x.get("rate", 20)))) for x in subs]
                item = "HMRC CIS300 monthly return"
                desc = "CIS300 tax month to %s: %d subcontractor(s), deductions %s%s" % (
                    pe, len(rows), _gbp(sum(r["deducted"] for r in rows)), " (nil return)" if d.get("nil") else "")
                extra = {"period_end": pe, "deadlines": cis.deadlines(pe), "rows": rows}
            else:
                xml = cis.verify_xml(con, d.get("subcontractors") or [], test=test, sender=d.get("sender") or "Company")
                item, desc, pe = "HMRC CIS verification request", "CIS verification of %d subcontractor(s)" % len(d.get("subcontractors") or []), _today()
                extra = {}
        except (cis.CISError, ValueError, KeyError) as e:
            raise ApiError(400, str(e))
        v = cis.validate(xml)
        out = dict(extra, validation=v, xml=xml, unverified=cis.UNVERIFIED)
        if d.get("request_approval"):
            if not v["ok"]:
                return 400, dict(out, error="Fix validation errors before requesting approval")
            out["approval"] = approvals.request(led, item, desc, xml, _who(d), pe, ext="xml")
        return 200, out
    if sub == "cis/statements":
        st = led.settings()
        con = {"name": st.get("company_name") or ctx.meta.get("name", ""), "paye_ref": st.get("paye_ref") or ""}
        pe = d.get("period_end") or cis.tax_month(_today())[1]
        saved = []
        try:
            for x in d.get("subcontractors") or []:
                x = dict(x, gross=_pence(x.get("gross")), materials=_pence(x.get("materials")))
                h = cis.deduction_statement_html(con, pe, x)
                name = "cis-statement-%s-%s.html" % (pe, re.sub(r"[^A-Za-z0-9]+", "-", x.get("trading_name") or x.get("surname") or "sub"))
                saved.append(_save_upload(ctx, "15-cis", name, h, overwrite=True))
        except (cis.CISError, ValueError, KeyError) as e:
            raise ApiError(400, str(e))
        return 200, {"saved": saved, "due_by": cis.deadlines(pe)["statements_due"]}
    if sub in ("cis/submit", "p11d/submit"):
        ref = d.get("ref")
        r = approvals.get(led, ref)
        types = ("HMRC CIS300 monthly return", "HMRC CIS verification request") if sub == "cis/submit" else ("HMRC P11D and P11D(b)",)
        if not r or r["item_type"] not in types:
            raise ApiError(404, "No such approval")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, r["item_type"])
        try:
            res = (cis if sub == "cis/submit" else p11d).submit(data.decode("utf-8"), _transport())
        except (rti.RtiError, ValueError) as e:
            raise ApiError(400, str(e))
        if res["status"] >= 400:
            return 502, dict(res, error="HMRC Transaction Engine returned HTTP %s" % res["status"])
        approvals.mark_executed(led, ref, _who(d), "TE HTTP %s" % res["status"], res["response"], ext="xml")
        return 200, res
    # P11D / P11D(b)
    if sub == "p11d/prepare":
        st = led.settings()
        employer = {"name": st.get("company_name") or ctx.meta.get("name", ""), "paye_ref": d.get("paye_ref") or st.get("paye_ref")}
        try:
            xml, summary = p11d.exb_xml(employer, d.get("tax_year") or "2026-27", _p11d_pence(d.get("employees") or []),
                                        payrolled=d.get("payrolled"),
                                        adjustments={k: (v[0], _pence(v[1])) for k, v in (d.get("adjustments") or {}).items()} or None, test=hmrc_env()[0] != "production")
        except (p11d.P11DError, ValueError, KeyError) as e:
            raise ApiError(400, str(e))
        v = p11d.validate(xml)
        out = {"validation": v, "summary": summary, "xml": xml, "unverified": p11d.UNVERIFIED}
        if d.get("request_approval"):
            if not v["ok"]:
                return 400, dict(out, error="Fix validation errors before requesting approval")
            out["approval"] = approvals.request(led, "HMRC P11D and P11D(b)", "P11D(b) %s: %d P11D(s), Class 1A %s on %s at %s%%" % (
                summary["tax_year"], summary["p11d_count"], _gbp(summary["nic_payable"]), _gbp(summary.get("adjusted_total", summary["total_benefit"])),
                summary["class1a_rate"]), xml, _who(d), "20%s-04-05" % summary["tax_year"][5:], ext="xml")
        return 200, out
    # Companies House
    if sub == "ch/lookup":
        try:
            return 200, ch.lookup(d.get("number") or led.settings().get("company_number"), _transport())
        except ch.CHError as e:
            raise ApiError(400, str(e))
    if sub in ("ch/accounts", "ch/cs01", "ch/ad01", "ch/psc01", "ch/psc07", "ch/pscverify"):
        comp = _company(led, ctx)
        try:
            n = int(d.get("submission_number") or (led.conn.execute("SELECT COUNT(*) FROM approvals WHERE item_type LIKE 'Companies House%'").fetchone()[0] + 1))
            if sub == "ch/accounts":
                # The CT computation is for HMRC (CT600) only - never put it on the public register.
                x = _ixbrl(ctx, led, dict(d, ct="0"))
                xml = ch.accounts_submission(comp, x.encode("utf-8"), "%06d" % n, test=ch.status()["environment"] == "test")
                item, desc = "Companies House accounts", "Accounts %s to %s (iXBRL)" % (d.get("from"), d.get("to"))
                xv = ixbrl.validate(x)
            elif sub == "ch/cs01":
                changes = d.get("changes") or {}
                xml = ch.confirmation_statement_submission(comp, d.get("review_date"), "%06d" % n, test=ch.status()["environment"] == "test",
                                                           registered_email=d.get("registered_email"), changes=changes,
                                                           directors=d.get("directors") or None)
                what = [k for k in ("sic_codes", "statement_of_capital", "shareholdings") if changes.get(k)]
                if d.get("registered_email"):
                    what.append("registered_email")
                item = "Companies House confirmation statement (CS01)"
                desc = "CS01 review date %s (%s)%s" % (d.get("review_date"), ("changes: " + ", ".join(what)) if what else "no changes",
                                                       "; %d director verification statement(s)" % len(d.get("directors")) if d.get("directors") else "")
                xv = None
            else:
                test = ch.status()["environment"] == "test"
                p = d.get("psc") or {}
                if sub == "ch/ad01":
                    xml = ch.registered_office_submission(comp, d.get("address") or {}, "%06d" % n, test=test)
                    a = d.get("address") or {}
                    item, desc = "Companies House registered office change (AD01)", "AD01 new registered office %s, %s" % (a.get("premise"), a.get("postcode"))
                elif sub == "ch/psc01":
                    xml = ch.psc_notification_submission(comp, p, d.get("notification_date") or _today(), "%06d" % n, test=test,
                                                         confirmation_date=d.get("confirmation_date"))
                    item, desc = "Companies House PSC notification (PSC01)", "PSC01 %s %s from %s" % (p.get("forename") or "", p.get("surname"), d.get("notification_date") or _today())
                elif sub == "ch/psc07":
                    xml = ch.psc_cessation_submission(comp, p, d.get("cessation_date") or _today(), "%06d" % n, test=test,
                                                      confirmation_date=d.get("confirmation_date"))
                    item, desc = "Companies House PSC cessation (PSC07)", "PSC07 %s %s ceased %s" % (p.get("forename") or "", p.get("surname"), d.get("cessation_date") or _today())
                else:
                    xml = ch.psc_verification_submission(comp, p, "%06d" % n, test=test)
                    item, desc = "Companies House PSC verification statement", "PSC verification details for %s %s" % (p.get("forename") or "", p.get("surname"))
                xv = None
        except (ch.CHError, KeyError, ValueError) as e:
            raise ApiError(400, str(e))
        v = ch.validate(xml)
        out = {"xml": xml, "validation": v, "ixbrl_validation": xv}
        if sub == "ch/cs01":
            out["identity_verification"] = ch.idv_check(d.get("review_date"), d.get("officers") or d.get("directors"), d.get("pscs"))
        if d.get("request_approval"):
            if not v["ok"] or (xv and not xv["ok"]):
                return 400, {"error": "Fix validation errors before requesting approval", "validation": v, "ixbrl_validation": xv}
            if out.get("identity_verification") and out["identity_verification"]["blockers"]:
                return 400, {"error": "Identity verification is incomplete", "identity_verification": out["identity_verification"], "validation": v}
            out["approval"] = approvals.request(led, item, desc, xml, _who(d), d.get("to") or d.get("review_date"), ext="xml")
        return 200, out
    if sub == "ch/submit":
        ref = d.get("ref")
        r = approvals.get(led, ref)
        if not r or not r["item_type"].startswith("Companies House"):
            raise ApiError(404, "No such Companies House approval")
        data = approvals.payload(led, ref)
        approvals.require_approved(led, ref, data, r["item_type"])
        try:
            res = ch.submit(ch.inject_credentials(data.decode("utf-8"), led.settings().get("company_number")), _transport())
        except ch.CHError as e:
            raise ApiError(400, str(e))
        if res["status"] >= 400:   # transport-level failure: leave the approval unused so it can be retried
            return 502, dict(res, error="Companies House gateway returned HTTP %s" % res["status"])
        approvals.mark_executed(led, ref, _who(d), "CH HTTP %s" % res["status"], res["response"], ext="xml")
        return 200, res
    # iXBRL
    if sub == "ixbrl/validate":
        x = _ixbrl(ctx, led, d)
        out = ixbrl.validate(x)
        if d.get("arelle"):
            out["arelle"] = ixbrl.arelle_validate(x)
        return 200, out
    if sub == "ixbrl/save":
        x = _ixbrl(ctx, led, d)
        rel = _save_upload(ctx, "10-year-end", "accounts-%s-ixbrl.xhtml" % (d.get("to") or _today()), x, overwrite=True)
        return 201, {"path": rel, "validation": ixbrl.validate(x)}
    # payroll
    if sub == "payroll/employees":
        return 201, {"id": payroll.add_employee(led, d.get("employee") or {}, _who(d))}
    if sub == "payroll/rates":
        ty = d.get("tax_year") or payroll.tax_year_for(d.get("pay_date") or _today())
        return 200, {"tax_year": ty, "table": payroll.rate_table(ty), "warnings": payroll.warnings_for(ty)}
    if sub == "payroll/override/request":
        ty = d.get("tax_year") or ""
        vals = d.get("values") or {}
        if not vals or not (d.get("reason") or "").strip():
            raise ApiError(400, "Give the PENDING items with the values to use and the reason (for example the source you checked).")
        try:
            payroll.table_with_overrides(ty, vals)
        except (LedgerError, KeyError, ValueError, TypeError) as e:
            raise ApiError(400, "Override not valid: %s" % e)
        payload = json.dumps({"tax_year": ty, "values": vals, "reason": d["reason"]}, indent=2, sort_keys=True)
        return 200, {"approval": approvals.request(led, "Payroll run with PENDING rates (override)",
                                                   "Use %s for %s (%s)" % (", ".join(sorted(vals)), ty, d["reason"][:120]), payload, _who(d),
                                                   ty, ext="json")}
    if sub == "payroll/run":
        overrides, ref = None, d.get("override_ref")
        if ref:
            r = approvals.get(led, ref)
            if not r or r["item_type"] != "Payroll run with PENDING rates (override)":
                raise ApiError(404, "No such override approval")
            data = approvals.payload(led, ref)
            approvals.require_approved(led, ref, data, r["item_type"])
            ov = json.loads(data.decode("utf-8"))
            overrides = ov["values"]
        try:
            rid = payroll.run_payroll(led, int(d.get("period") or 1), d.get("pay_date"), d.get("items") or {}, _who(d),
                                      d.get("source_document"), d.get("frequency", "monthly"), overrides=overrides)
        except payroll.PendingRates as e:
            return 409, {"error": str(e), "pending": e.items, "tax_year": e.tax_year}
        if ref:
            approvals.mark_executed(led, ref, _who(d), "Used for pay run %s" % rid, json.dumps({"run_id": rid}), ext="json")
        ty = payroll.tax_year_for(d.get("pay_date"))
        return 201, {"run_id": rid, "tax_year": ty, "rate_warnings": payroll.warnings_for(ty), "overrides_used": sorted(overrides or [])}
    if sub == "payroll/post":
        return 201, payroll.post_pay_run(led, int(d.get("run_id")), _who(d))
    if sub == "payroll/calc":
        emp = d.get("employee") or {}
        emp.setdefault("tax_code", "1257L")
        emp.setdefault("ni_letter", "A")
        from decimal import Decimal
        ty = payroll.tax_year_for(d.get("pay_date") or _today())
        if ty not in payroll.RATES_BY_YEAR:
            raise ApiError(400, "No payroll rate table for %s." % ty)
        ov = d.get("preview_values") or None
        missing = [m for m in payroll.pending_needed(ty, [emp], d.get("frequency", "monthly")) if m not in (ov or {})]
        if missing:
            return 409, {"error": "PENDING rates for %s: %s. Give preview_values to see a what-if (not saved)." % (ty, ", ".join(missing)),
                         "pending": missing, "tax_year": ty}
        try:
            with payroll.rates_for(ty, ov):
                res = payroll._jsonable(payroll.calculate(emp, int(d.get("period") or 1), Decimal(str(d.get("gross") or 0)), d.get("ytd") or {},
                                                          d.get("frequency", "monthly"), d.get("pay_date")))
        except LedgerError as e:
            raise ApiError(400, str(e))
        return 200, dict(res, tax_year=ty, rate_warnings=payroll.warnings_for(ty), preview_values_used=sorted(ov or []))
    from . import global_api
    r = global_api.post(ctx, led, sub, d)
    if r is not None:
        return r
    raise ApiError(404, "Not found")


def _hmrc(fn, ctx, d):
    try:
        return fn(_hmrc_client(ctx, d))
    except oauth.NotAuthorised as e:
        raise ApiError(401, str(e))
    except hmrc_api.HmrcError as e:
        return {"error": "HMRC returned %s" % e.status, "hmrc": e.body}
    except ValueError as e:
        raise ApiError(400, str(e))


def _save_upload(ctx, folder, filename, text, overwrite=False):
    """Keep a copy of every imported file in the client archive so entries trace to a source document."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(filename or "upload.txt"))[:120] or "upload.txt"
    d = os.path.join(ctx.dir, folder)
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(name)
    target, i = os.path.join(d, name), 1
    while os.path.exists(target) and not overwrite:
        i += 1
        target = os.path.join(d, "%s-%d%s" % (stem, i, ext))
    with open(target, "w", encoding="utf-8") as f:
        f.write(text or "")
    return os.path.relpath(target, ctx.dir).replace(os.sep, "/")


def oauth_callback(q):
    if _q(q, "error"):
        return "HMRC sign-in was cancelled or refused: %s" % _q(q, "error_description", _q(q, "error")), False
    try:
        r = oauth.exchange(_q(q, "code", ""), _q(q, "state", ""), _transport())
    except oauth.NotAuthorised as e:
        return str(e), False
    return "Connected to HMRC (%s) for %s. Tokens are held in memory only." % (r["scope"], r["client"]), True


def safe_quote(s):
    return quote(s or "")
