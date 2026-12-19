"""
Member 4 - read-only tools that the AI agent is allowed to call.

Design rules
------------
* Every function here is READ-ONLY. Nothing writes, edits or deletes the
  tax-rule dataset, and nothing is saved anywhere (drafts are plain dicts).
* The company profile is bound to the ToolBox on the server. The model only
  passes small arguments (country, query, rule_id), so it can never change
  the facts being screened.
* Tax facts (thresholds, deadlines, penalties, URLs, dates) come only from
  data/tax_rules.json or Member 2's screening functions - never from the model.
* Missing facts are reported, never assumed.
"""

import json
import os
import re
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))  # lets us import Member 2's tax_lookup

import tax_lookup  # noqa: E402  (Member 2's module - used, not modified)

REPO_DIR = TOOLS_DIR.parents[1]
DEFAULT_RULES_PATH = REPO_DIR / "data" / "tax_rules.json"

# The exact spellings shared by the whole team.
COUNTRIES = ["India", "Singapore", "United Kingdom", "United Arab Emirates"]

_ALIASES = {
    "india": "India",
    "singapore": "Singapore",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "uae": "United Arab Emirates",
    "united arab emirates": "United Arab Emirates",
}

# Which global-turnover currency maps to which Member 2 field, per country.
_TURNOVER_FIELD = {
    "India": ("INR", "annual_turnover"),
    "Singapore": ("SGD", "annual_turnover"),
    "United Kingdom": ("GBP", "last_12_months"),
    "United Arab Emirates": ("AED", "last_12_months"),
}
_TURNOVER_PERIODS = {"annual", "last_12_months", "calendar_year"}

# Plain-English questions for fields Member 2's validation can report missing.
FIELD_QUESTIONS = {
    "annual_turnover": "annual taxable turnover",
    "expected_next_12_months": "expected taxable turnover for the next 12 months",
    "last_12_months": "taxable turnover for the last 12 months",
    "next_30_days": "expected taxable turnover for the next 30 days",
    "state": "the Indian state the business operates from",
    "supply_type": "supply type (goods, services or both)",
    "overseas_business": "whether the business is based overseas (yes/no)",
    "non_resident": "whether the business is a non-resident (yes/no)",
    "other_party_responsible": "whether another UAE party is responsible for VAT (yes/no)",
}


class RulesUnavailable(Exception):
    """Raised when the verified tax-rule dataset cannot be loaded."""


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def canonical_country(name):
    """Return the exact team spelling for a country, or None if unsupported."""
    return _ALIASES.get(str(name or "").strip().lower())


def load_rules(path=None):
    """Load the verified rules (read-only). Raises RulesUnavailable on any problem."""
    path = Path(path or os.environ.get("TAX_RULES_PATH") or DEFAULT_RULES_PATH)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RulesUnavailable(f"Could not load tax rules from {path.name}: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise RulesUnavailable("Tax rule dataset is empty or not a list.")
    return data


def _text(value, fallback="unknown"):
    """Deadlines/penalties may be null or 'unknown' - always show something honest."""
    if value is None or str(value).strip() == "":
        return fallback
    return str(value)


def _rule_ref(rule):
    """The citation block attached to every claim."""
    return {
        "rule_id": rule.get("rule_id"),
        "country": rule.get("country"),
        "title": rule.get("rule_name"),
        "tax_type": rule.get("tax_type"),
        "source_url": rule.get("official_source_url"),
        "last_verified": rule.get("last_verified"),
    }


def _is_indirect(rule):
    tax_type = str(rule.get("tax_type", "")).lower()
    return "gst" in tax_type or "vat" in tax_type or "value added" in tax_type


def _is_corporate(rule):
    return "corporate" in str(rule.get("tax_type", "")).lower()


# ----------------------------------------------------------------------------
# Conflict detection (test T3)
# ----------------------------------------------------------------------------

def detect_conflicts(rules):
    """
    Find rule_ids that appear more than once with inconsistent content.
    The discrepancy is reported; it is never silently resolved.
    """
    groups = {}
    for rule in rules:
        groups.setdefault(rule.get("rule_id"), []).append(rule)

    conflicts = []
    for rule_id, records in groups.items():
        if len(records) < 2:
            continue
        differing = []
        for field in ("filing_deadline", "penalty_terms", "applicability"):
            seen = {json.dumps(r.get(field), sort_keys=True) for r in records}
            if len(seen) > 1:
                differing.append(field)
        if not differing:
            continue
        conflicts.append({
            "rule_id": rule_id,
            "country": records[0].get("country"),
            "differing_fields": differing,
            "records": [
                {
                    "source_url": r.get("official_source_url"),
                    "last_verified": r.get("last_verified"),
                    "filing_deadline": _text(r.get("filing_deadline")),
                    "penalty_terms": _text(r.get("penalty_terms")),
                    "conditions": (r.get("applicability") or {}).get("conditions", []),
                    "looks_official": bool(re.search(
                        r"https?://[^/]*\.gov(\.[a-z]{2})?(/|$)",
                        str(r.get("official_source_url", "")),
                    )),
                }
                for r in records
            ],
        })
    return conflicts


# ----------------------------------------------------------------------------
# Draft action (never saved)
# ----------------------------------------------------------------------------

def create_draft_action(rule, rationale):
    """
    Prepare a suggested reminder. It is only a dict: nothing is stored and
    nothing is confirmed. Only the UI's explicit Confirm button can approve it.
    """
    ref = _rule_ref(rule)
    return {
        "id": f"draft-{ref['rule_id']}",
        "title": f"Review {ref['title']}",
        "jurisdiction": ref["country"],
        "due_date": _text(rule.get("filing_deadline"), fallback=None),  # text as published; None if unverified
        "rationale": rationale,
        "source_rule": ref["rule_id"],
        "source_url": ref["source_url"],
        "status": "draft",
        "requires_confirmation": True,
    }


# ----------------------------------------------------------------------------
# The ToolBox - what the agent can actually call
# ----------------------------------------------------------------------------

class ToolBox:
    """Read-only tools bound to ONE company profile and ONE rule set."""

    def __init__(self, company_profile, rules):
        self.profile = company_profile or {}
        self.rules = rules
        self.conflicts = detect_conflicts(rules)
        self._conflicted_ids = {c["rule_id"] for c in self.conflicts}
        self.assumptions = []     # e.g. "global turnover used as ..."
        self.ledger = []          # every tool result, for response assembly
        self._applicability = {}  # country -> cached result
        self._drafts = {}

    # -- internal ----------------------------------------------------------

    def _rules_for(self, country):
        return [r for r in self.rules if canonical_country(r.get("country")) == country]

    def _flat_profile(self, country):
        """Build the flat per-country dict Member 2's functions expect."""
        details = (self.profile.get("country_details") or {}).get(country, {})
        flat = {"company_id": self.profile.get("company_id"), "country": country}
        for key, value in details.items():
            flat[key] = value.strip().lower() if (
                isinstance(value, str) and key in {
                    "inter_state_supply", "ecommerce", "reverse_charge",
                    "exclusive_goods_supplier", "eligible_for_goods_threshold",
                    "overseas_business", "non_resident", "other_party_responsible",
                    "supply_type",
                }
            ) else value

        turnover = self.profile.get("turnover")
        currency, field = _TURNOVER_FIELD[country]
        if (
            isinstance(turnover, dict)
            and turnover.get("amount") is not None
            and str(turnover.get("currency", "")).upper() == currency
            and turnover.get("period") in _TURNOVER_PERIODS
            and flat.get(field) in (None, "")
        ):
            flat[field] = turnover["amount"]
            note = (f"{country}: the turnover you entered ({currency} {turnover['amount']}, "
                    f"{turnover['period']}) was used as {field}.")
            if note not in self.assumptions:
                self.assumptions.append(note)
        return flat

    def _classify_indirect(self, rule, flat, screening):
        ref = _rule_ref(rule)
        reasons = screening.get("reasons", [])
        review = screening.get("needs_review", [])
        base = dict(ref, threshold=screening.get("threshold"), reasons=reasons,
                    needs_review=review, conditions=(rule.get("applicability") or {}).get("conditions", []))
        if reasons:
            status = ("Potentially liable - further verification required" if review
                      else "Potentially liable - verify registration requirement")
            return dict(base, bucket="applies", status=status,
                        reason=" ".join(reasons + review))
        if review:
            return dict(base, bucket="unknown", status="Cannot determine",
                        reason=" ".join(review))
        return dict(base, bucket="unknown", status="No threshold trigger identified",
                    reason="The figures provided do not reach the registration threshold. "
                           "Other conditions may still apply - verify with the official source.")

    def _classify_corporate(self, rule):
        ref = _rule_ref(rule)
        wanted = (rule.get("applicability") or {}).get("entity_type")
        have = str(self.profile.get("entity_type") or "").strip().lower()
        conditions = (rule.get("applicability") or {}).get("conditions", [])
        base = dict(ref, conditions=conditions)
        if not have:
            return dict(base, bucket="unknown", status="Cannot determine",
                        reason="Entity type was not provided.", missing=["entity_type"])
        if wanted and have != str(wanted).lower():
            return dict(base, bucket="unknown", status="Entity type does not match this rule",
                        reason=f"This rule is written for entity type '{wanted}', "
                               f"but the profile says '{have}'.")
        return dict(base, bucket="applies",
                    status="Potentially applies - entity type matches; verify conditions",
                    reason="The entity type matches this rule. Liability depends on the "
                           "conditions listed, which are not fully checked by this prototype.")

    # -- tool 1: search -----------------------------------------------------

    def search_tax_rules(self, query, country=None):
        """Keyword search over rule names, tax types and conditions."""
        wanted = canonical_country(country) if country else None
        words = [w for w in re.findall(r"[a-z0-9]+", str(query or "").lower()) if len(w) > 2]
        hits = []
        for rule in self.rules:
            if wanted and canonical_country(rule.get("country")) != wanted:
                continue
            haystack = " ".join([
                str(rule.get("rule_name", "")), str(rule.get("tax_type", "")),
                " ".join((rule.get("applicability") or {}).get("conditions", [])),
            ]).lower()
            score = sum(1 for w in words if w in haystack)
            if score or not words:
                hits.append((score, rule))
        hits.sort(key=lambda pair: -pair[0])
        result = {
            "tool": "search_tax_rules",
            "matches": [dict(_rule_ref(r), filing_deadline=_text(r.get("filing_deadline")),
                             penalty_terms=_text(r.get("penalty_terms")))
                        for _, r in hits[:6]],
        }
        self.ledger.append(result)
        return result

    # -- tool 2: applicability ----------------------------------------------

    def check_company_applicability(self, country):
        """Screen the bound company profile against every rule for one country."""
        canon = canonical_country(country)
        if canon is None:
            result = {"tool": "check_company_applicability", "country": country,
                      "supported": False,
                      "message": f"'{country}' is not a supported jurisdiction. "
                                 f"Supported: {', '.join(COUNTRIES)}."}
            self.ledger.append(result)
            return result
        if canon in self._applicability:
            return self._applicability[canon]

        flat = self._flat_profile(canon)
        errors = tax_lookup.validate_company_profile(flat)
        rules = self._rules_for(canon)
        items, missing = [], []

        for rule in rules:
            if rule.get("rule_id") in self._conflicted_ids:
                continue  # reported separately as a conflict, never guessed
            if _is_corporate(rule):
                items.append(self._classify_corporate(rule))
            elif _is_indirect(rule):
                if errors:
                    items.append(dict(_rule_ref(rule), bucket="unknown",
                                      status="Cannot determine",
                                      reason="Required company facts are missing or invalid.",
                                      conditions=(rule.get("applicability") or {}).get("conditions", [])))
                else:
                    checker = {
                        "India": tax_lookup.check_india_gst,
                        "Singapore": tax_lookup.check_singapore_gst,
                        "United Kingdom": tax_lookup.check_uk_vat,
                        "United Arab Emirates": tax_lookup.check_uae_vat,
                    }[canon]
                    try:
                        items.append(self._classify_indirect(rule, flat, checker(flat)))
                    except (KeyError, ValueError, TypeError) as exc:
                        items.append(dict(_rule_ref(rule), bucket="unknown",
                                          status="Cannot determine",
                                          reason=f"Screening could not run ({exc}).",
                                          conditions=[]))
            else:
                items.append(dict(_rule_ref(rule), bucket="unknown", status="Cannot determine",
                                  reason="This prototype has no screening logic for this rule type.",
                                  conditions=(rule.get("applicability") or {}).get("conditions", [])))

        missing_fields = {m.rsplit(":", 1)[-1].strip() for m in errors if m.startswith("Missing")}
        for message in errors:
            if message.startswith("Missing"):
                field = message.rsplit(":", 1)[-1].strip()
                missing.append({"country": canon, "field": field,
                                "question": f"{canon}: please provide "
                                            f"{FIELD_QUESTIONS.get(field, field)}."})
            elif not any(f in message for f in missing_fields):
                # e.g. "annual_turnover must be a valid number" - a real problem with a given value.
                # Skipped when the field was already reported missing (avoids a duplicate line).
                missing.append({"country": canon, "field": None,
                                "question": f"{canon}: {message}"})

        result = {"tool": "check_company_applicability", "country": canon, "supported": True,
                  "rules": items, "missing": missing,
                  "determinable": not errors}
        self._applicability[canon] = result
        self.ledger.append(result)
        return result

    # -- tool 3: deadlines ----------------------------------------------------

    def get_deadlines(self, country):
        """Return deadline and penalty text exactly as verified in the dataset."""
        canon = canonical_country(country)
        if canon is None:
            result = {"tool": "get_deadlines", "country": country, "supported": False,
                      "deadlines": []}
        else:
            result = {"tool": "get_deadlines", "country": canon, "supported": True,
                      "deadlines": [
                          dict(_rule_ref(r), deadline=_text(r.get("filing_deadline")),
                               penalty_terms=_text(r.get("penalty_terms")))
                          for r in self._rules_for(canon)
                          if r.get("rule_id") not in self._conflicted_ids
                      ]}
        self.ledger.append(result)
        return result

    # -- tool 4: draft reminder (never saved) ---------------------------------

    def draft_reminder(self, rule_id):
        """Prepare a DRAFT reminder for a rule already found to apply."""
        for check in self._applicability.values():
            for item in check.get("rules", []):
                if item["rule_id"] == rule_id and item["bucket"] == "applies":
                    rule = next(r for r in self.rules if r.get("rule_id") == rule_id)
                    draft = create_draft_action(rule, item["reason"])
                    self._drafts[draft["id"]] = draft
                    result = {"tool": "draft_reminder", "draft": draft,
                              "note": "Draft only. Nothing is saved until the user presses Confirm."}
                    self.ledger.append(result)
                    return result
        result = {"tool": "draft_reminder", "error":
                  f"{rule_id} has not been established as applicable, so no draft was created."}
        self.ledger.append(result)
        return result

    # -- dispatch ----------------------------------------------------------------

    def call(self, name, arguments):
        """Run one tool by name. Unknown tools and bad arguments return an error, never raise."""
        allowed = {
            "search_tax_rules": self.search_tax_rules,
            "check_company_applicability": self.check_company_applicability,
            "get_deadlines": self.get_deadlines,
            "draft_reminder": self.draft_reminder,
        }
        func = allowed.get(name)
        if func is None:
            return {"error": f"Tool '{name}' is not available."}
        try:
            return func(**(arguments or {}))
        except TypeError as exc:
            return {"error": f"Bad arguments for {name}: {exc}"}

    def drafts(self):
        return list(self._drafts.values())


# ----------------------------------------------------------------------------
# Tool schemas given to the model (Anthropic tool-use format)
# ----------------------------------------------------------------------------

TOOL_SCHEMAS = [
    {
        "name": "search_tax_rules",
        "description": "Search the verified tax-rule dataset by keyword (rule names, tax types, conditions). "
                       "Read-only. Optionally limit to one country.",
        "input_schema": {"type": "object",
                         "properties": {"query": {"type": "string"},
                                        "country": {"type": "string",
                                                    "enum": COUNTRIES}},
                         "required": ["query"]},
    },
    {
        "name": "check_company_applicability",
        "description": "Screen the user's company profile against all verified rules for ONE country. "
                       "Returns which rules apply, which cannot be determined, and which facts are missing. "
                       "The company profile is supplied by the server - do not pass it.",
        "input_schema": {"type": "object",
                         "properties": {"country": {"type": "string", "enum": COUNTRIES}},
                         "required": ["country"]},
    },
    {
        "name": "get_deadlines",
        "description": "Get filing deadlines and penalty terms for ONE country, exactly as verified. "
                       "'unknown' means the dataset does not have a verified value.",
        "input_schema": {"type": "object",
                         "properties": {"country": {"type": "string", "enum": COUNTRIES}},
                         "required": ["country"]},
    },
    {
        "name": "draft_reminder",
        "description": "Prepare a DRAFT reminder for a rule that check_company_applicability found to apply. "
                       "Creates a draft only; it is never saved without the user pressing Confirm.",
        "input_schema": {"type": "object",
                         "properties": {"rule_id": {"type": "string"}},
                         "required": ["rule_id"]},
    },
]
