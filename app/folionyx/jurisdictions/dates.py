"""Due-date rule language used by jurisdiction packs.

A rule is plain data, for example
    {"rule": "offset", "anchor": "period_end", "months": 9, "day": "same_or_last"}
    {"rule": "fixed", "month": 1, "day": 31, "year": "calendar_next"}
    {"rule": "tax_month_day", "day": 22}
so new countries are added as data only. Holidays are not modelled; a pack may ask for
weekends to roll to the next business day ("business_day_roll": "next_business_day").
"""
import calendar
import datetime

RULES = ("offset", "fixed", "tax_month_day", "event")
ANCHORS = ("period_end", "review_period_end", "vat_quarter_end", "calendar_quarter_end", "fiscal_quarter_end")


class RuleError(ValueError):
    pass


def last_day(y, m):
    return calendar.monthrange(y, m)[1]


def is_month_end(d):
    return d.day == last_day(d.year, d.month)


def add_months(d, months, day=None):
    """Move d by whole months. day: None/'same' (clamped), 'same_or_last', 'last' or an int."""
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    ld = last_day(y, m)
    if day == "last" or (day == "same_or_last" and is_month_end(d)):
        return datetime.date(y, m, ld)
    if isinstance(day, int):
        if not 1 <= day <= 31:
            raise RuleError("day out of range")
        return datetime.date(y, m, min(day, ld))
    return datetime.date(y, m, min(d.day, ld))


def roll(d, mode):
    if mode == "next_business_day":
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
    elif mode == "previous_business_day":
        while d.weekday() >= 5:
            d -= datetime.timedelta(days=1)
    elif mode not in (None, ""):
        raise RuleError("unknown roll mode %r" % mode)
    return d


def offset(anchor, rule, entity=None):
    entity = entity or {}
    months = rule.get("months", 0)
    days = rule.get("days", 0)
    for ex in rule.get("exceptions", []):
        if ex.get("if_period_end_month") == anchor.month:
            months = ex.get("months", months)
    fs = entity.get("filer_status")
    if fs and fs in (rule.get("by_filer_status") or {}):
        days = rule["by_filer_status"][fs]
    for flag, m in (rule.get("by_flag") or {}).items():
        if (entity.get("flags") or {}).get(flag):
            months = m
    cy = rule.get("calendar_year")
    if cy and anchor.month == 12 and anchor.day == 31:
        return datetime.date(anchor.year + 1, cy["month"], cy["day"])
    d = add_months(anchor, months, rule.get("day")) if months else anchor
    return d + datetime.timedelta(days=days)


def fixed(rule, ref_year):
    """ref_year is the calendar year the period belongs to (see year modes)."""
    mode = rule.get("year", "calendar_next")
    y = {"calendar_next": ref_year + 1, "calendar_same": ref_year, "tax_year_end": ref_year, "tax_year_end_plus_1": ref_year + 1}.get(mode)
    if y is None:
        raise RuleError("unknown year mode %r" % mode)
    day = rule["day"]
    return datetime.date(y, rule["month"], last_day(y, rule["month"]) if day == "last" else day)


def check_rule(rule):
    """Return a list of problems with a rule (empty when fine)."""
    if rule is None:
        return []
    errs = []
    r = rule.get("rule")
    if r not in RULES:
        return ["unknown rule %r" % r]
    if r == "offset":
        if rule.get("anchor") not in ANCHORS:
            errs.append("unknown anchor %r" % rule.get("anchor"))
        if not (rule.get("months") or rule.get("days")):
            errs.append("offset needs months or days")
        dy = rule.get("day")
        if dy not in (None, "same", "same_or_last", "last") and not isinstance(dy, int):
            errs.append("bad day %r" % dy)
    if r == "fixed":
        if not (1 <= int(rule.get("month", 0)) <= 12):
            errs.append("bad month")
        if rule.get("day") != "last" and not isinstance(rule.get("day"), int):
            errs.append("bad day")
        if rule.get("year", "calendar_next") not in ("calendar_next", "calendar_same", "tax_year_end", "tax_year_end_plus_1"):
            errs.append("bad year mode")
    if r == "tax_month_day" and not isinstance(rule.get("day"), int):
        errs.append("tax_month_day needs a day")
    return errs
