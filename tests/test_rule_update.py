
from rule_updater import (
    load_json,
    update_rule,
    RULE_FILE,
    HISTORY_FILE
)

# Load the current rules
rules = load_json(RULE_FILE)

# Select the India rule
test_rule = next(
    rule for rule in rules
    if rule["rule_id"] == "IN-GST-001"
)

# Create a test update
updated_rule = test_rule.copy()

updated_rule["rule_name"] = (
    "TEST UPDATE - India GST Registration Rule"
)

updated_rule["last_verified"] = "2026-12-19"

# Apply update
print("\nTESTING RULE UPDATE")

result = update_rule(updated_rule)

print("Result:", result)

# Check updated rule
new_rules = load_json(RULE_FILE)

for rule in new_rules:
    if rule["rule_id"] == "IN-GST-001":
        print("New rule name:", rule["rule_name"])

# Check history
history = load_json(HISTORY_FILE)

print("History entries:", len(history))

if history:
    print("Previous rule name:",
          history[-1]["previous_version"]["rule_name"])
    print("Version:", history[-1]["version"])
