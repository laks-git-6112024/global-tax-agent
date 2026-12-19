
from rule_updater import load_json, save_json, RULE_FILE, HISTORY_FILE

rules = load_json(RULE_FILE)
history = load_json(HISTORY_FILE)

if not history:
    print("No test update found.")
    exit()

last_entry = history[-1]

if (
    last_entry["rule_id"] == "IN-GST-001"
    and rules[0]["rule_name"] == "TEST UPDATE - India GST Registration Rule"
):
    original_rule = last_entry["previous_version"]

    for index, rule in enumerate(rules):
        if rule["rule_id"] == "IN-GST-001":
            rules[index] = original_rule
            break

    history.pop()

    save_json(RULE_FILE, rules)
    save_json(HISTORY_FILE, history)

    print("Original India rule restored!")
    print("Test history entry removed.")

else:
    print("Safety check failed. No files changed.")
