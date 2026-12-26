
import json
import math
import operator
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TAX_RULES_FILE = PROJECT_ROOT / "data" / "tax_rules.json"
SUPPORTED_OPERATORS = {
    "greater_than": operator.gt,
    "less_than": operator.lt,
    "equal_to": operator.eq,
    "greater_than_or_equal": operator.ge,
    "less_than_or_equal": operator.le,
    "not_equal_to": operator.ne,
}
REQUIRED_RULE_FIELDS = (
    "rule_id",
    "country",
    "rule_name",
    "tax_type",
    "applicability",
    "filing_deadline",
    "penalty_terms",
    "official_source_url",
    "last_verified",
)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_condition(condition, index):
    if isinstance(condition, str) and condition.strip():
        return True, ""
    if not isinstance(condition, dict):
        return False, f"Condition {index} must be a non-empty string or object."

    field = condition.get("field")
    if not isinstance(field, str) or not field.strip():
        return False, f"Condition {index} requires a non-empty field."

    condition_operator = condition.get("operator")
    if (
        not isinstance(condition_operator, str)
        or condition_operator not in SUPPORTED_OPERATORS
    ):
        return False, (
            f"Condition {index} has unsupported operator "
            f"{condition_operator!r}."
        )

    value = condition.get("value")
    if isinstance(value, float) and not math.isfinite(value):
        return False, f"Condition {index} value must be finite."
    if value is None or not isinstance(value, (str, int, float, bool)):
        return False, f"Condition {index} value must be a scalar."

    data_type = condition.get("data_type")
    if data_type is not None:
        type_matches = {
            "number": _is_number(value),
            "string": isinstance(value, str),
            "boolean": isinstance(value, bool),
        }
        if (
            not isinstance(data_type, str)
            or data_type not in type_matches
            or not type_matches[data_type]
        ):
            return False, f"Condition {index} has an invalid data_type or value."

    if isinstance(value, bool) and condition_operator not in {
        "equal_to",
        "not_equal_to",
    }:
        return False, f"Condition {index} uses an ordering operator with a boolean."
    return True, ""


def validate_rule(rule, existing_rules=None):
    if not isinstance(rule, dict):
        return False, "Rule must be an object."

    for field in REQUIRED_RULE_FIELDS:
        value = rule.get(field)
        if field == "applicability":
            if not isinstance(value, dict):
                return False, "Applicability must be an object."
        elif not isinstance(value, str) or not value.strip():
            return False, f"Missing or invalid required field: {field}"

    conditions = rule["applicability"].get("conditions")
    if not isinstance(conditions, list):
        return False, "Applicability conditions must be a list."
    for index, condition in enumerate(conditions):
        valid, message = _validate_condition(condition, index)
        if not valid:
            return False, message

    for existing in existing_rules or []:
        if (
            isinstance(existing, dict)
            and existing.get("rule_id") == rule["rule_id"]
        ):
            return False, f"Duplicate rule_id: {rule['rule_id']}"
    return True, "Rule validation successful."


def validate_tax_rules(rules):
    if not isinstance(rules, list):
        return False, "Tax rules database must be a list."

    seen_ids = set()
    for index, rule in enumerate(rules):
        valid, message = validate_rule(rule)
        if not valid:
            return False, f"Rule at index {index}: {message}"
        rule_id = rule["rule_id"]
        if rule_id in seen_ids:
            return False, f"Duplicate rule_id: {rule_id}"
        seen_ids.add(rule_id)
    return True, "Tax rules database is valid."


def load_tax_rules(path=None):
    file_path = Path(path) if path is not None else TAX_RULES_FILE
    with file_path.open("r", encoding="utf-8") as file:
        rules = json.load(file)
    valid, message = validate_tax_rules(rules)
    if not valid:
        raise ValueError(message)
    return rules


# ----------------------------------
# 2. COUNTRY NORMALIZATION
# ----------------------------------

def normalize_country(country):
    aliases = {
        "uk": "united kingdom",
        "uae": "united arab emirates"
    }

    country = str(country or "").strip().casefold()
    return aliases.get(country, country)


def _is_gst_vat_rule(rule):
    tax_type = str(rule.get("tax_type", "")).casefold()
    return "gst" in tax_type or "vat" in tax_type


def _is_corporate_income_tax_rule(rule):
    category = str(rule.get("category", rule.get("tax_category", "")))
    tax_type = str(rule.get("tax_type", ""))
    label = f"{category} {tax_type}".casefold()
    return (
        ("corporate" in label or "corporation" in label)
        and "tax" in label
    )


def validate_company_profile(company):
    if not isinstance(company, dict) or not company:
        return ["Invalid or empty company profile."]

    country = normalize_country(company.get("country", ""))
    if not country:
        return ["Missing required field: country"]

    rules = get_country_rules(country)
    if not rules:
        return [f"No tax rules found for country: {company.get('country')}"]

    errors = []
    legacy_required_fields = {
        "india": ["annual_turnover", "state", "supply_type"],
        "singapore": ["annual_turnover", "expected_next_12_months"],
        "united kingdom": [
            "last_12_months",
            "next_30_days",
            "overseas_business",
        ],
        "united arab emirates": [
            "non_resident",
            "other_party_responsible",
        ],
    }
    legacy_screening = (
        country in legacy_required_fields
        and any(_is_gst_vat_rule(rule) for rule in rules)
    )
    fields = list(legacy_required_fields.get(country, [])) if legacy_screening else []

    if country == "united arab emirates" and legacy_screening:
        if str(company.get("non_resident", "")).strip().casefold() == "no":
            fields.extend(["last_12_months", "next_30_days"])

    for rule in rules:
        applicability = rule.get("applicability", {})
        for condition in applicability.get("conditions", []):
            if isinstance(condition, dict) and condition.get("field"):
                fields.append(condition["field"])

    for field in dict.fromkeys(fields):
        if (
            field not in company
            or company[field] is None
            or str(company[field]).strip() == ""
        ):
            errors.append(f"Missing required field: {field}")

    numeric_fields = {
        "india": ["annual_turnover"],
        "singapore": ["annual_turnover", "expected_next_12_months"],
        "united kingdom": ["last_12_months", "next_30_days"],
        "united arab emirates": ["last_12_months", "next_30_days"],
    }
    for field in numeric_fields.get(country, []):
        if field in company:
            try:
                value = float(company[field])
                if not math.isfinite(value):
                    errors.append(f"{field} must be a finite number.")
                elif value < 0:
                    errors.append(f"{field} cannot be negative.")
            except (ValueError, TypeError):
                errors.append(f"{field} must be a valid number.")

    if country == "india":
        if str(company.get("supply_type", "")).strip().casefold() not in {
            "goods",
            "services",
            "both",
        }:
            errors.append("Invalid supply_type. Use goods, services or both.")

    yes_no_fields = {
        "united kingdom": ["overseas_business"],
        "united arab emirates": ["non_resident", "other_party_responsible"],
        "india": [
            "inter_state_supply",
            "ecommerce",
            "reverse_charge",
            "exclusive_goods_supplier",
            "eligible_for_goods_threshold",
        ],
    }
    for field in yes_no_fields.get(country, []):
        if field in company and str(company[field]).strip().casefold() not in {
            "yes",
            "no",
        }:
            errors.append(f"{field} must be yes or no.")

    return errors

def get_country_rules(country):
    country = normalize_country(country)
    return [
        rule for rule in load_tax_rules()
        if normalize_country(rule.get("country")) == country
    ]


def get_rule_by_id(rule_id):
    for rule in load_tax_rules():
        if rule.get("rule_id") == rule_id:
            return rule
    return None


def get_rules_by_tax_type(tax_type):
    tax_type = str(tax_type or "").strip().casefold()
    return [
        rule for rule in load_tax_rules()
        if rule.get("tax_type", "").strip().casefold() == tax_type
    ]


def get_rules_by_country_and_tax_type(country, tax_type):
    country = normalize_country(country)
    tax_type = str(tax_type or "").strip().casefold()
    return [
        rule
        for rule in load_tax_rules()
        if normalize_country(rule.get("country")) == country
        and rule.get("tax_type", "").strip().casefold() == tax_type
    ]


def get_available_countries():
    return sorted({rule["country"] for rule in load_tax_rules()})


def get_available_tax_types():
    return sorted({rule["tax_type"] for rule in load_tax_rules()})


def _compare_condition_value(actual, expected, condition_operator):
    if _is_number(expected):
        if not _is_number(actual) and not isinstance(actual, str):
            raise TypeError("Expected a numeric profile value.")
        try:
            actual = float(actual)
            expected = float(expected)
        except (ValueError, TypeError, OverflowError) as error:
            raise TypeError("Expected a numeric profile value.") from error
        if not math.isfinite(actual) or not math.isfinite(expected):
            raise ValueError("Numeric values must be finite.")
    elif isinstance(expected, bool):
        if not isinstance(actual, bool):
            raise TypeError("Expected a boolean profile value.")
    elif not isinstance(actual, str):
        raise TypeError("Expected a string profile value.")

    return SUPPORTED_OPERATORS[condition_operator](actual, expected)


def evaluate_rule(rule, company):
    result = {
        "rule_id": rule.get("rule_id") if isinstance(rule, dict) else None,
        "rule_name": rule.get("rule_name") if isinstance(rule, dict) else None,
        "status": "Further assessment required",
        "conditions": [],
        "reasons": [],
        "needs_review": [],
    }

    valid, message = validate_rule(rule)
    if not valid:
        result["needs_review"].append(message)
        return result
    if not isinstance(company, dict):
        result["needs_review"].append("Company profile must be an object.")
        return result

    conditions = rule["applicability"]["conditions"]
    descriptive_conditions = []
    for condition in conditions:
        if isinstance(condition, str):
            descriptive_conditions.append(condition)
            continue

        field = condition["field"]
        if field not in company or company[field] is None or company[field] == "":
            result["conditions"].append({
                "field": field,
                "operator": condition["operator"],
                "expected": condition["value"],
                "actual": None,
                "matched": None,
            })
            result["needs_review"].append(
                f"Missing required company profile field: {field}"
            )
            continue

        actual = company[field]
        try:
            matched = _compare_condition_value(
                actual,
                condition["value"],
                condition["operator"],
            )
        except (TypeError, ValueError, OverflowError) as error:
            result["conditions"].append({
                "field": field,
                "operator": condition["operator"],
                "expected": condition["value"],
                "actual": actual,
                "matched": None,
            })
            result["needs_review"].append(f"{field}: {error}")
            continue

        result["conditions"].append({
            "field": field,
            "operator": condition["operator"],
            "expected": condition["value"],
            "actual": actual,
            "matched": matched,
        })

    if descriptive_conditions:
        result["reasons"].extend(descriptive_conditions)
        result["needs_review"].append(
            "Descriptive applicability conditions require human assessment."
        )
    elif not conditions:
        result["needs_review"].append(
            "The rule has no applicability conditions to evaluate."
        )
    elif result["needs_review"]:
        pass
    elif all(condition["matched"] for condition in result["conditions"]):
        result["status"] = "Potentially applicable"
    else:
        result["status"] = "Not triggered"

    return result


def _summarize_rule_assessments(assessments):
    statuses = [assessment["status"] for assessment in assessments]
    reasons = [
        reason
        for assessment in assessments
        for reason in assessment["reasons"]
    ]
    needs_review = [
        item
        for assessment in assessments
        for item in assessment["needs_review"]
    ]

    if "Potentially applicable" in statuses:
        status = "Potentially applicable - verify registration requirement"
    elif "Further assessment required" in statuses:
        status = "Further assessment required"
    else:
        status = "No configured condition triggered"

    return {
        "status": status,
        "reasons": reasons,
        "needs_review": needs_review,
    }


# ----------------------------------
# 5. INDIA GST SCREENING
# ----------------------------------

def check_india_gst(company):

    turnover = float(company["annual_turnover"])
    supply_type = company["supply_type"].lower()
    state = company["state"].lower()

    special_states = [
        "manipur", "mizoram", "nagaland", "tripura"
    ]

    reasons = []
    needs_review = []

    if supply_type == "services":
        threshold = 1000000 if state in special_states else 2000000

    elif supply_type == "goods":

        eligible = (
            company.get("exclusive_goods_supplier") == "yes"
            and company.get("eligible_for_goods_threshold") == "yes"
        )

        if eligible:
            threshold = 4000000
        else:
            threshold = 2000000
            needs_review.append(
                "Eligibility for the higher goods threshold needs verification."
            )

    elif supply_type == "both":
        threshold = 2000000
        needs_review.append(
            "Mixed goods and services supplies require verification."
        )

    else:
        return {
            "status": "Needs review",
            "reasons": ["Invalid supply type."],
            "needs_review": []
        }

    if turnover > threshold:
        reasons.append("Turnover exceeds the selected basic threshold.")

    if company.get("inter_state_supply") == "yes":
        needs_review.append("Inter-state supply conditions need verification.")

    if company.get("ecommerce") == "yes":
        needs_review.append("E-commerce registration conditions need verification.")

    if company.get("reverse_charge") == "yes":
        needs_review.append("Reverse-charge registration conditions need verification.")

    return make_assessment(threshold, reasons, needs_review)


# ----------------------------------
# 6. SINGAPORE GST SCREENING
# ----------------------------------

def check_singapore_gst(company):

    threshold = 1000000
    reasons = []
    needs_review = []

    past = float(company["annual_turnover"])
    future = float(company["expected_next_12_months"])

    if past >= threshold:
        reasons.append(
            "Calendar-year taxable turnover reaches or exceeds SGD 1 million."
        )

    if future >= threshold:
        reasons.append(
            "Expected taxable turnover reaches or exceeds SGD 1 million."
        )

    return make_assessment(threshold, reasons, needs_review)


# ----------------------------------
# 7. UK VAT SCREENING
# ----------------------------------

def check_uk_vat(company):

    threshold = 90000
    reasons = []
    needs_review = []

    past = float(company["last_12_months"])
    future = float(company["next_30_days"])

    if past > threshold:
        reasons.append(
            "Taxable turnover in the last 12 months exceeds GBP 90,000."
        )

    if future > threshold:
        needs_review.append(
            "Expected taxable turnover in the next 30 days needs verification."
        )

    if company.get("overseas_business") == "yes":
        needs_review.append(
            "Overseas business VAT registration conditions need verification."
        )

    return make_assessment(threshold, reasons, needs_review)


# ----------------------------------
# 8. UAE VAT SCREENING
# ----------------------------------

def check_uae_vat(company):

    threshold = 375000
    reasons = []
    needs_review = []

    if company.get("non_resident") == "yes":

        if company.get("other_party_responsible") == "yes":
            needs_review.append(
                "Verify whether another UAE party is responsible for VAT."
            )
        else:
            reasons.append(
                "Non-resident business may require registration regardless of turnover."
            )

    else:

        past = float(company["last_12_months"])
        future = float(company["next_30_days"])

        if past > threshold:
            reasons.append(
                "Taxable supplies and imports exceed AED 375,000."
            )

        if future > threshold:
            reasons.append(
                "Expected taxable supplies and imports exceed AED 375,000."
            )

    return make_assessment(threshold, reasons, needs_review)


# ----------------------------------
# 9. COMMON ASSESSMENT
# ----------------------------------

def make_assessment(threshold, reasons, needs_review):

    if needs_review:
        status = "Further assessment required"

    elif reasons:
        status = "Potentially liable - verify registration requirement"

    else:
        status = "No threshold trigger identified - verify other conditions"

    return {
        "status": status,
        "threshold": threshold,
        "reasons": reasons,
        "needs_review": needs_review
    }


# ----------------------------------
# 10. GET MATCHING RULES
# ----------------------------------

def get_compliance_result(company):
    rules = get_country_rules(company.get("country", ""))
    results = []
    for rule in rules:
        result = dict(rule)
        result["conditions"] = rule["applicability"]["conditions"]
        result["deadline"] = rule["filing_deadline"]
        result["source"] = rule["official_source_url"]
        results.append(result)
    return results


def process_company(company):
    if not isinstance(company, dict) or not company:
        return {"error": "Company details missing or invalid."}

    errors = validate_company_profile(company)

    if errors:
        return {
            "company_id": company.get("company_id"),
            "country": company.get("country"),
            "status": "Invalid or incomplete profile",
            "errors": errors
        }

    country = normalize_country(company.get("country"))
    matching_rules = get_country_rules(country)
    rule_assessments = []
    for rule in matching_rules:
        result = evaluate_rule(rule, company)
        result["tax_type"] = rule["tax_type"]
        result["is_corporate_tax"] = _is_corporate_income_tax_rule(rule)
        rule_assessments.append(result)

    legacy_screeners = {
        "india": check_india_gst,
        "singapore": check_singapore_gst,
        "united kingdom": check_uk_vat,
        "united arab emirates": check_uae_vat,
    }
    legacy_gst_vat_rules = [
        rule
        for rule in matching_rules
        if _is_gst_vat_rule(rule)
        and all(
            isinstance(condition, str)
            for condition in rule["applicability"]["conditions"]
        )
    ]
    if country in legacy_screeners and legacy_gst_vat_rules:
        assessment = legacy_screeners[country](company)
    else:
        non_corporate_assessments = [
            item
            for item in rule_assessments
            if not item["is_corporate_tax"]
        ]
        if non_corporate_assessments:
            assessment = _summarize_rule_assessments(
                non_corporate_assessments
            )
        else:
            assessment = {
                "status": "Further assessment required",
                "reasons": [],
                "needs_review": [
                    "Corporate income tax rules are informational; "
                    "tax liability is not calculated."
                ],
            }

    rules = get_compliance_result(company)
    return {
        "company_id": company.get("company_id"),
        "country": company.get("country"),
        "status": assessment["status"],
        "assessment": assessment,
        "rules": rules,
        "rule_assessments": rule_assessments,
        "message": (
            "Preliminary tax rule screening only. "
            "No tax payable calculation is performed; verify applicable "
            "requirements with official sources."
        )
    }
