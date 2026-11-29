"""Approval gate. Nothing is ever submitted to HMRC or Companies House unless:
1. an approval request exists for the exact payload (sha256 of the bytes that will be sent);
2. a named human approver has approved it in the UI (name, role, method and timestamp are recorded);
3. the approval has not already been used.
Every event is also appended to archive/<client>/approval-log.csv (same columns as templates/approval-log.csv)."""
import csv
import datetime
import hashlib
import os

from . import db as _db
from .ledger import LedgerError

CSV_COLUMNS = ["approval_id", "date_requested", "client", "item_type", "description", "period", "amount_gbp", "requested_by_agent",
               "approver_name", "approver_role", "approval_date", "approval_method", "approval_evidence_path", "decision", "conditions",
               "executed_by", "executed_date", "submission_reference_path", "notes"]
ITEM_TYPES = {"HMRC VAT return", "HMRC ITSA cumulative update", "HMRC RTI FPS", "HMRC RTI EPS", "Companies House accounts",
              "Companies House confirmation statement (CS01)", "HMRC CT600",
              "Companies House registered office change (AD01)", "Companies House PSC notification (PSC01)",
              "Companies House PSC cessation (PSC07)", "Companies House PSC verification statement",
              "HMRC CIS300 monthly return", "HMRC CIS verification request", "HMRC P11D and P11D(b)",
              "Payroll run with PENDING rates (override)",
              "Tax saving recommendation", "Client reminder (outgoing message)", "Refund claim", "VAT registration application"}
METHODS = {"in person", "video call", "email", "signed document", "phone (confirmed in writing)", "Folionyx UI"}


def sha256(payload):
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _csv_append(client_dir, row):
    path = os.path.join(client_dir, "approval-log.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in CSV_COLUMNS})


def _row_to_csv(client_dir, r, notes):
    return {"approval_id": r["approval_ref"], "date_requested": r["requested_at"], "client": os.path.basename(client_dir),
            "item_type": r["item_type"], "description": r["description"], "period": r["period"] or "",
            "amount_gbp": "" if r["amount"] is None else "%.2f" % (r["amount"] / 100.0), "requested_by_agent": r["requested_by"],
            "approver_name": r["approver_name"] or "", "approver_role": r["approver_role"] or "", "approval_date": r["decided_at"] or "",
            "approval_method": r["approval_method"] or "", "approval_evidence_path": r["approval_evidence_path"] or "",
            "decision": r["decision"], "conditions": r["conditions"] or "", "executed_by": r["executed_by"] or "",
            "executed_date": r["executed_at"] or "", "submission_reference_path": r["result_path"] or "", "notes": notes}


def request(led, item_type, description, payload, requested_by, period=None, amount=None, ext="json"):
    if item_type not in ITEM_TYPES:
        raise LedgerError("Unknown approval item type")
    if not (requested_by or "").strip():
        raise LedgerError("Record who is requesting approval")
    client_dir = led.client_dir
    n = led.conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] + 1
    ref = "APR-%s-%04d" % (datetime.date.today().strftime("%Y%m%d"), n)
    folder = os.path.join(client_dir, "approvals")
    os.makedirs(folder, exist_ok=True)
    fname = "%s-payload.%s" % (ref, ext)
    data = payload.encode("utf-8") if isinstance(payload, str) else payload
    with open(os.path.join(folder, fname), "wb") as f:
        f.write(data)
    rel = os.path.join("approvals", fname)
    led.conn.execute("INSERT INTO approvals(approval_ref,item_type,description,period,amount,payload_sha256,payload_path,requested_by,requested_at)"
                     " VALUES (?,?,?,?,?,?,?,?,?)", (ref, item_type, description, period, amount, sha256(data), rel, requested_by, _db.now()))
    _db.audit(led.conn, requested_by, "approval_requested", "approvals", ref, {"item_type": item_type, "sha256": sha256(data)})
    r = get(led, ref)
    _csv_append(client_dir, _row_to_csv(client_dir, r, "requested; payload %s sha256 %s" % (rel, r["payload_sha256"])))
    return r


def get(led, ref):
    r = led.conn.execute("SELECT * FROM approvals WHERE approval_ref=?", (ref,)).fetchone()
    return dict(r) if r else None


def list_all(led):
    return _db.rows(led.conn.execute("SELECT * FROM approvals ORDER BY id DESC"))


def payload(led, ref):
    r = get(led, ref)
    if not r:
        raise LedgerError("No such approval")
    with open(os.path.join(led.client_dir, r["payload_path"]), "rb") as f:
        return f.read()


def decide(led, ref, decision, approver_name, approver_role, method, evidence_path=None, conditions=None, recorded_by=None):
    """recorded_by: the signed-in Folionyx user who entered the decision (when accounts are on); kept in the audit
    trail and the CSV notes. The approver may be someone else (e.g. the client approving by email)."""
    r = get(led, ref)
    if not r:
        raise LedgerError("No such approval")
    if r["decision"] != "pending":
        raise LedgerError("This approval has already been %s" % r["decision"])
    if decision not in ("approved", "rejected"):
        raise LedgerError("Decision must be approved or rejected")
    name = (approver_name or "").strip()
    if len(name) < 3 or name.lower().endswith("bot") or name.lower() in ("system", "folionyx", "admin", "test"):
        raise LedgerError("The approver must be a named person (the client or the responsible accountant), not an agent or system.")
    if not (approver_role or "").strip():
        raise LedgerError("Record the approver's role (e.g. Director, Client, Responsible accountant)")
    if method not in METHODS:
        raise LedgerError("Approval method must be one of: " + ", ".join(sorted(METHODS)))
    if sha256(payload(led, ref)) != r["payload_sha256"]:
        raise LedgerError("The stored payload has changed since approval was requested. Request a fresh approval.")
    led.conn.execute("UPDATE approvals SET decision=?, approver_name=?, approver_role=?, approval_method=?, approval_evidence_path=?, decided_at=?, conditions=?"
                     " WHERE approval_ref=?", (decision, name, approver_role.strip(), method, evidence_path, _db.now(), conditions, ref))
    info = {"role": approver_role, "method": method}
    if recorded_by:
        info["recorded_by"] = recorded_by
    _db.audit(led.conn, recorded_by or name, "approval_" + decision, "approvals", ref, info)
    r = get(led, ref)
    _csv_append(led.client_dir, _row_to_csv(led.client_dir, r, decision + ("; recorded by " + recorded_by if recorded_by else "")))
    return r


def require_approved(led, ref, data, item_type):
    """Raise unless `ref` is an unused, approved approval for exactly these bytes."""
    r = get(led, ref)
    if not r:
        raise LedgerError("Submission refused: no approval record %s" % ref)
    if r["item_type"] != item_type:
        raise LedgerError("Submission refused: approval %s is for %s" % (ref, r["item_type"]))
    if r["decision"] != "approved" or not r["approver_name"] or not r["decided_at"]:
        raise LedgerError("Submission refused: approval %s is %s - a named approver must approve it first" % (ref, r["decision"]))
    if r["executed_at"]:
        raise LedgerError("Submission refused: approval %s was already used on %s" % (ref, r["executed_at"]))
    if sha256(data) != r["payload_sha256"]:
        raise LedgerError("Submission refused: what would be sent differs from what was approved. Request a new approval.")
    return r


def mark_executed(led, ref, who, submission_ref, result_bytes, ext="json"):
    folder = os.path.join(led.client_dir, "approvals")
    fname = "%s-result.%s" % (ref, ext)
    with open(os.path.join(folder, fname), "wb") as f:
        f.write(result_bytes if isinstance(result_bytes, bytes) else str(result_bytes).encode("utf-8"))
    led.conn.execute("UPDATE approvals SET executed_at=?, executed_by=?, submission_ref=?, result_path=? WHERE approval_ref=?",
                     (_db.now(), who, submission_ref, os.path.join("approvals", fname), ref))
    _db.audit(led.conn, who, "submitted", "approvals", ref, {"submission_ref": submission_ref})
    r = get(led, ref)
    _csv_append(led.client_dir, _row_to_csv(led.client_dir, r, "executed; reference %s" % submission_ref))
    return r
