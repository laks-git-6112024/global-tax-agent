
import json
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).parent

RULE_FILE = BASE_DIR / "tax_rules.json"
HISTORY_FILE = BASE_DIR / "rule_history.json"


# ----------------------------------
# 1. LOAD JSON
# ----------------------------------

def load_json(path):

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


# ----------------------------------
# 2. SAVE JSON
# ----------------------------------

def save_json(path, data):

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)


# ----------------------------------
# 3. VALIDATE RULE
# ----------------------------------

def validate_rule(rule):

    required_fields = [
        "rule_id",
        "country",
        "rule_name",
        "tax_type",
        "applicability",
        "filing_deadline",
        "penalty_terms",
        "official_source_url",
        "last_verified"
    ]

    for field in required_fields:
        if field not in rule or rule[field] in (None, ""):
            return False, f"Missing required field: {field}"

    if not isinstance(rule["applicability"], dict):
        return False, "Applicability must be a dictionary."

    if not isinstance(rule["applicability"].get("conditions"), list):
        return False, "Applicability conditions must be a list."

    return True, "Rule validation successful."


# ----------------------------------
# 4. UPDATE RULE
# ----------------------------------

def update_rule(updated_rule):

    try:
        rules = load_json(RULE_FILE)
        history = load_json(HISTORY_FILE)

    except (FileNotFoundError, json.JSONDecodeError):
        return "Error: Rule or history file is missing or invalid."

    if not isinstance(rules, list) or not isinstance(history, list):
        return "Error: Invalid JSON structure."

    valid, message = validate_rule(updated_rule)

    if not valid:
        return message

    for index, old_rule in enumerate(rules):

        if old_rule.get("rule_id") == updated_rule["rule_id"]:

            if old_rule == updated_rule:
                return "No changes detected."

            # Calculate version number
            previous_versions = [
                item for item in history
                if item.get("rule_id") == updated_rule["rule_id"]
            ]

            version = len(previous_versions) + 1

            # Preserve previous version
            history.append({
                "rule_id": old_rule["rule_id"],
                "version": version,
                "previous_version": old_rule,
                "updated_at": datetime.now(timezone.utc).isoformat()
            })

            # Replace old rule
            rules[index] = updated_rule

            save_json(RULE_FILE, rules)
            save_json(HISTORY_FILE, history)

            return "Rule updated. Previous version preserved."

    return "Rule ID not found."


# ----------------------------------
# 5. DISPLAY CURRENT RULES
# ----------------------------------

def display_current_rules():

    rules = load_json(RULE_FILE)

    print("\nCURRENT TAX RULES")

    for rule in rules:
        print(
            rule["rule_id"],
            "-",
            rule["rule_name"],
            "| Country:",
            rule["country"]
        )


# ----------------------------------
# 6. DISPLAY RULE HISTORY
# ----------------------------------

def display_rule_history():

    history = load_json(HISTORY_FILE)

    print("\nRULE VERSION HISTORY")

    if not history:
        print("No previous versions available.")
        return

    for item in history:
        print(
            item["rule_id"],
            "| Version:",
            item["version"],
            "| Updated:",
            item["updated_at"]
        )


# ----------------------------------
# 7. MAIN
# ----------------------------------

if __name__ == "__main__":

    print("TAX RULE UPDATER")

    display_current_rules()

    print("\nRule updater ready.")

    display_rule_history()
