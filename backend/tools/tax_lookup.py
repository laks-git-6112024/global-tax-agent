
import json
from pathlib import Path


# ----------------------------------
# 1. LOAD TAX RULES
# ----------------------------------

def load_tax_rules():
    file_path = Path(__file__).parent / "tax_rules.json"

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


# ----------------------------------
# 2. COUNTRY NORMALIZATION
# ----------------------------------

def normalize_country(country):
    aliases = {
        "uk": "united kingdom",
        "uae": "united arab emirates"
    }

    country = str(country or "").strip().lower()
    return aliases.get(country, country)


# ----------------------------------
# 3. INPUT VALIDATION
# ----------------------------------

def validate_company_profile(company):
    errors = []

    if not isinstance(company, dict) or not company:
        return ["Invalid or empty company profile."]

    country = normalize_country(company.get("country", ""))

    required_fields = {
        "india": [
            "annual_turnover", "state", "supply_type"
        ],
        "singapore": [
            "annual_turnover", "expected_next_12_months"
        ],
        "united kingdom": [
            "last_12_months", "next_30_days",
            "overseas_business"
        ],
        "united arab emirates": [
            "non_resident", "other_party_responsible"
        ]
    }

    if country not in required_fields:
        return ["Unsupported or missing country."]

    fields = required_fields[country]

    if country == "united arab emirates":
        if str(company.get("non_resident", "")).strip().lower() == "no":
            fields = fields + ["last_12_months", "next_30_days"]

    for field in fields:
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
        "united arab emirates": ["last_12_months", "next_30_days"]
    }

    for field in numeric_fields[country]:
        if field in fields and field not in company:
            continue

        if field in company:
            try:
                value = float(company[field])
                if value < 0:
                    errors.append(f"{field} cannot be negative.")
            except (ValueError, TypeError):
                errors.append(f"{field} must be a valid number.")

    if country == "india":
        if str(company.get("supply_type", "")).strip().lower() not in [
            "goods", "services", "both"
        ]:
            errors.append(
                "Invalid supply_type. Use goods, services or both."
            )

    yes_no_fields = []

    if country == "united kingdom":
        yes_no_fields = ["overseas_business"]
    elif country == "united arab emirates":
        yes_no_fields = ["non_resident", "other_party_responsible"]
    elif country == "india":
        yes_no_fields = [
            "inter_state_supply",
            "ecommerce",
            "reverse_charge",
            "exclusive_goods_supplier",
            "eligible_for_goods_threshold"
        ]

    for field in yes_no_fields:
        if field in company and str(company[field]).strip().lower() not in [
            "yes", "no"
        ]:
            errors.append(f"{field} must be yes or no.")

    return errors


# ----------------------------------
# 4. TAX RULE RETRIEVAL
# ----------------------------------

def get_country_rules(country):

    country = normalize_country(country)
    rules = load_tax_rules()

    return [
        rule for rule in rules
        if normalize_country(rule.get("country")) == country
    ]


def get_rule_by_id(rule_id):

    rules = load_tax_rules()

    for rule in rules:
        if rule.get("rule_id") == rule_id:
            return rule

    return None


def get_rules_by_tax_type(tax_type):

    rules = load_tax_rules()

    return [
        rule for rule in rules
        if rule.get("tax_type", "").lower() == tax_type.lower()
    ]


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
        results.append({
            "rule_id": rule["rule_id"],
            "rule_name": rule["rule_name"],
            "conditions": rule["applicability"]["conditions"],
            "deadline": rule["filing_deadline"],
            "source": rule["official_source_url"],
            "last_verified": rule["last_verified"]
        })

    return results


# ----------------------------------
# 11. MAIN INTEGRATION FUNCTION
# ----------------------------------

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

    if country == "india":
        assessment = check_india_gst(company)

    elif country == "singapore":
        assessment = check_singapore_gst(company)

    elif country == "united kingdom":
        assessment = check_uk_vat(company)

    elif country == "united arab emirates":
        assessment = check_uae_vat(company)

    else:
        return {"error": "Unsupported country."}

    rules = get_compliance_result(company)

    return {
        "company_id": company.get("company_id"),
        "country": company.get("country"),
        "status": assessment["status"],
        "assessment": assessment,
        "rules": rules,
        "message": (
            "Preliminary screening only. "
            "Verify applicable tax requirements with official sources."
        )
    }
