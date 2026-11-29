"""Jurisdiction plug-in engine.

A jurisdiction pack is a JSON file in folionyx/data/packs/ (GB.json, US.json, US-DE.json, ...).
Packs are data: entity types, size tiers, GAAP, taxes and rates by date, filing obligations
(as due-date rules, see dates.py), statutory registers and e-invoicing rules. Each fact has a
status (CONFIRMED / ANNOUNCED / PROPOSED / DERIVED / STATUTORY / PENDING) and, unless PENDING,
a source id from _sources.json. PENDING facts have no value and are never used for a filing.

Code plug-ins (the existing HMRC and Companies House modules) are referenced by name in a
pack's "plugins" map, so adding a country with no automation needs a JSON file only.
"""
import copy
import importlib.util
import json
import os
import re

from . import dates

PACK_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "packs")
STATUSES = ("CONFIRMED", "ANNOUNCED", "PROPOSED", "DERIVED", "STATUTORY", "PENDING")
TIERS = ("micro", "small", "medium", "large", "listed")
GROUP_ROLES = ("standalone", "parent", "subsidiary")
FLAGS = ("vat_registered", "employer", "cis_contractor", "pays_contractors", "ccpc_sbd_3_months")
CODE_RE = re.compile(r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$")
_cache = {}


class PackError(ValueError):
    pass


def _load():
    if _cache.get("dir") == PACK_DIR and _cache.get("packs"):
        return _cache
    packs = {}
    for fn in sorted(os.listdir(PACK_DIR)):
        if fn.endswith(".json") and not fn.startswith("_"):
            with open(os.path.join(PACK_DIR, fn), encoding="utf-8") as f:
                p = json.load(f)
            packs[p["code"]] = p
    with open(os.path.join(PACK_DIR, "_sources.json"), encoding="utf-8") as f:
        sources = json.load(f)
    with open(os.path.join(PACK_DIR, "_roadmap.json"), encoding="utf-8") as f:
        roadmap = json.load(f)
    _cache.clear()
    _cache.update({"dir": PACK_DIR, "packs": packs, "sources": sources, "roadmap": roadmap})
    return _cache


def reload():
    _cache.clear()
    return _load()


def codes():
    return sorted(_load()["packs"])


def sources():
    return _load()["sources"]


def roadmap():
    return _load()["roadmap"]


def get(code):
    p = _load()["packs"].get(code)
    if not p:
        raise PackError("No jurisdiction pack %r" % code)
    return copy.deepcopy(p)


def countries():
    """Top-level selectable packs (not subdivisions and not the EU umbrella)."""
    return [c for c, p in sorted(_load()["packs"].items()) if not p.get("parent") and p.get("entity_types")] + \
           [c for c, p in sorted(_load()["packs"].items()) if p.get("parent") == "EU"]


# ------------------------------------------------------------------ facts and validation
def walk_facts(obj, path=""):
    """Yield (path, dict) for every dict carrying a 'status' key."""
    if isinstance(obj, dict):
        if "status" in obj:
            yield path, obj
        for k, v in obj.items():
            yield from walk_facts(v, path + "/" + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_facts(v, "%s[%d]" % (path, i))


def validate(pack, srcs=None):
    """Return a list of problems. Empty list = pack is usable."""
    srcs = srcs if srcs is not None else sources()
    errs = []
    if not CODE_RE.match(pack.get("code", "")):
        errs.append("bad code")
    for k in ("name", "level", "currency"):
        if not pack.get(k):
            errs.append("missing %s" % k)
    for path, f in walk_facts(pack):
        st = f.get("status")
        if st not in STATUSES:
            errs.append("%s: unknown status %r" % (path, st))
            continue
        if st == "PENDING":
            if f.get("value") is not None:
                errs.append("%s: PENDING fact has a value" % path)
            if f.get("due") is not None:
                errs.append("%s: PENDING obligation has a due rule" % path)
            for k, v in f.items():
                if k not in ("value", "status", "note", "id", "name", "unit", "applies", "frequency", "authority", "due", "source", "threshold", "scope"):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        errs.append("%s: PENDING fact carries a number in %r" % (path, k))
        else:
            s = f.get("source")
            if not s:
                errs.append("%s: %s fact has no source" % (path, st))
            elif s not in srcs:
                errs.append("%s: unknown source %r" % (path, s))
        if "due" in f and st != "PENDING":
            for e in dates.check_rule(f["due"]):
                errs.append("%s: %s" % (path, e))
    for ob in pack.get("obligations", []):
        if ob.get("status") != "PENDING" and not ob.get("due"):
            errs.append("obligation %s has no due rule" % ob.get("id"))
    for s in (pack.get("business_day_roll_source"),):
        if s and s not in srcs:
            errs.append("unknown roll source %r" % s)
    for sub in pack.get("subdivisions", []):
        if sub not in _load()["packs"]:
            errs.append("subdivision pack %s missing" % sub)
    return errs


def validate_sources(srcs=None):
    srcs = srcs if srcs is not None else sources()
    errs = []
    nums = {}
    for k, s in srcs.items():
        if not str(s.get("url", "")).startswith("https://"):
            errs.append("%s: url must be https" % k)
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", s.get("accessed", "")):
            errs.append("%s: accessed date missing" % k)
        if s["n"] in nums and not k.startswith("SOURCES#"):
            errs.append("%s: number %s reused by %s" % (k, s["n"], nums[s["n"]]))
        nums.setdefault(s["n"], k)
    return errs


def summary(code):
    p = get(code)
    facts = [f for _, f in walk_facts(p)]
    return {"code": p["code"], "name": p["name"], "level": p["level"], "parent": p.get("parent"), "currency": p["currency"],
            "entity_types": [{"id": e["id"], "name": e["name"], "kind": e.get("kind"), "template": e.get("template", "company")} for e in p.get("entity_types", [])],
            "subdivisions": [{"code": s, "name": get(s)["name"]} for s in p.get("subdivisions", [])],
            "tiers": [t["tier"] for t in (p.get("size_tiers") or {}).get("tiers", [])] + (["large", "listed"] if p.get("size_tiers") else []),
            "counts": {st: sum(1 for f in facts if f.get("status") == st) for st in STATUSES},
            "obligations": len(p.get("obligations", [])), "pending": p.get("pending", [])}


# ------------------------------------------------------------------ entity model
def resolve(country, subdivision=None):
    """Country pack merged with its subdivision (state/province) and parent umbrella (EU)."""
    base = get(country)
    layers = [base]
    if base.get("parent") and base["parent"] in _load()["packs"]:
        layers.insert(0, get(base["parent"]))
    if subdivision:
        if subdivision not in base.get("subdivisions", []):
            raise PackError("%s is not a subdivision of %s" % (subdivision, country))
        layers.append(get(subdivision))
    out = copy.deepcopy(base)
    out["layers"] = [l["code"] for l in layers]
    out["obligations"] = []
    out["taxes"] = []
    out["e_invoicing"] = []
    seen_einv = set()
    for l in layers:
        for ob in l.get("obligations", []):
            o = dict(ob); o["pack"] = l["code"]; o.setdefault("business_day_roll", l.get("business_day_roll"))
            out["obligations"].append(o)
        for t in l.get("taxes", []):
            t = dict(t); t["pack"] = l["code"]; out["taxes"].append(t)
        for e in l.get("e_invoicing", []):
            if e.get("id") in seen_einv:
                continue
            seen_einv.add(e.get("id")); e = dict(e); e["pack"] = l["code"]; out["e_invoicing"].append(e)
        if l.get("sales_tax_nexus"):
            out["sales_tax_nexus"] = dict(l["sales_tax_nexus"], pack=l["code"])
    return out


def classify_size(pack, metrics, listed=False):
    """Indicative size tier from {turnover, balance_sheet, employees} (local currency).

    Uses the pack's 'at least 2 of 3 not exceeded' table. The two-consecutive-years rule needs
    prior-year figures, so the answer is marked indicative."""
    if listed:
        return {"tier": "listed", "indicative": False, "basis": "listed entity"}
    st = pack.get("size_tiers") or {}
    tiers = st.get("tiers") or []
    if not tiers:
        return {"tier": None, "indicative": True, "basis": "no size table in pack (%s)" % st.get("status", "PENDING")}
    for t in tiers:
        mx = t["max"]
        ok = sum(1 for k in ("turnover", "balance_sheet", "employees") if k in metrics and metrics[k] is not None and float(metrics[k]) <= mx[k])
        if ok >= 2:
            return {"tier": t["tier"], "indicative": True, "basis": st.get("basis"), "status": st.get("status"), "source": st.get("source")}
    return {"tier": "large", "indicative": True, "basis": st.get("basis"), "status": st.get("status"), "source": st.get("source")}


def consolidation(pack, entity):
    g = (entity.get("group") or {}).get("role", "standalone")
    if g != "parent":
        return {"required": False, "reason": "not a parent company"}
    rule = pack.get("consolidation") or {}
    if rule.get("status") == "PENDING":
        return {"required": None, "reason": "consolidation rule PENDING for this jurisdiction", "status": "PENDING"}
    if rule.get("rule") == "small_group_exempt" and entity.get("size_tier") in ("micro", "small"):
        return {"required": False, "reason": "small group exemption (check the group is not ineligible)", "status": rule.get("status"), "source": rule.get("source")}
    return {"required": True, "reason": rule.get("value"), "status": rule.get("status"), "source": rule.get("source")}


def gaap_options(pack, tier):
    out = []
    for g in pack.get("gaap", []):
        if g.get("status") == "PENDING":
            out.append({"id": g.get("id"), "name": g.get("name"), "status": "PENDING", "note": g.get("note")})
        elif not g.get("tiers") or tier in g["tiers"] or tier is None:
            out.append({k: g.get(k) for k in ("id", "name", "status", "source", "coa", "note")})
    return out


def validate_entity(e):
    """Normalise and check an entity description. Raises PackError."""
    if not isinstance(e, dict):
        raise PackError("entity must be an object")
    country = (e.get("country") or "").upper()
    if country not in codes():
        raise PackError("Choose a country with a pack: %s" % ", ".join(countries()))
    pack = get(country)
    if not pack.get("entity_types"):
        raise PackError("%s has no entity types - pick a country, not an umbrella pack" % country)
    sub = (e.get("subdivision") or "").upper() or None
    if sub and sub not in pack.get("subdivisions", []):
        raise PackError("%s is not a subdivision of %s" % (sub, country))
    forms = {t["id"]: t for t in pack["entity_types"]}
    lf = e.get("legal_form")
    if lf not in forms:
        raise PackError("Choose a legal form for %s: %s" % (country, ", ".join(forms)))
    tier = e.get("size_tier") or "auto"
    if tier not in TIERS + ("auto",):
        raise PackError("size_tier must be one of %s or auto" % ", ".join(TIERS))
    group = e.get("group") or {}
    role = group.get("role", "standalone")
    if role not in GROUP_ROLES:
        raise PackError("group role must be standalone, parent or subsidiary")
    ye = e.get("year_end") or ""
    if ye and not re.match(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", ye):
        raise PackError("year_end must be MM-DD")
    inc = e.get("incorporated") or None
    if inc and not re.match(r"^\d{4}-\d{2}-\d{2}$", inc):
        raise PackError("incorporated must be YYYY-MM-DD")
    flags = {k: bool((e.get("flags") or {}).get(k)) for k in FLAGS}
    out = {"country": country, "subdivision": sub, "legal_form": lf, "legal_form_name": forms[lf]["name"], "kind": forms[lf].get("kind"),
           "size_tier": tier, "listed": bool(e.get("listed")) or tier == "listed", "group": {"role": role, "parent": group.get("parent") or None,
           "members": [str(m)[:120] for m in (group.get("members") or [])][:200]},
           "year_end": ye or None, "incorporated": inc, "flags": flags, "pack_level": pack["level"]}
    if e.get("vat_stagger") is not None:
        if int(e["vat_stagger"]) not in (1, 2, 3):
            raise PackError("vat_stagger must be 1, 2 or 3")
        out["vat_stagger"] = int(e["vat_stagger"])
    if e.get("filer_status"):
        if e["filer_status"] not in ("large_accelerated", "accelerated", "non_accelerated"):
            raise PackError("filer_status must be large_accelerated, accelerated or non_accelerated")
        out["filer_status"] = e["filer_status"]
    if e.get("cs01_review_date"):
        if not re.match(r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", e["cs01_review_date"]):
            raise PackError("cs01_review_date must be MM-DD")
        out["cs01_review_date"] = e["cs01_review_date"]
    if e.get("metrics"):
        m = {k: e["metrics"].get(k) for k in ("turnover", "balance_sheet", "employees") if e["metrics"].get(k) not in (None, "")}
        out["metrics"] = {k: float(v) for k, v in m.items()}
        if tier == "auto":
            out["size_classification"] = classify_size(pack, out["metrics"], out["listed"])
            out["size_tier"] = out["size_classification"]["tier"] or "auto"
    out["template"] = forms[lf].get("template", "company")
    return out


def plugin_available(pack, name):
    mod = (pack.get("plugins") or {}).get(name)
    if not mod:
        return False
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False
