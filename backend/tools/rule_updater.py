
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from backend.tools.tax_lookup import (
    TAX_RULES_FILE,
    validate_rule,
    validate_tax_rules,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RULE_FILE = TAX_RULES_FILE
HISTORY_FILE = PROJECT_ROOT / "data" / "rule_history.json"


# ----------------------------------
# 1. LOAD JSON
# ----------------------------------

def load_json(path):
    with Path(path).open("r", encoding="utf-8") as file:
        return json.load(file)


# ----------------------------------
# 2. SAVE JSON
# ----------------------------------

def save_json(path, data):
    path = Path(path)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4, ensure_ascii=False, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_name, path)
    except (OSError, TypeError, ValueError):
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise


def _commit_json_files(changes):
    staged = {}
    originals = {}
    replaced = []
    try:
        for path, data in changes.items():
            path = Path(path)
            originals[path] = path.read_bytes() if path.exists() else None
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{path.name}.",
                suffix=".tmp",
                dir=path.parent,
            )
            staged[path] = temporary_name
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=4, ensure_ascii=False, allow_nan=False)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())

        for path, temporary_name in staged.items():
            os.replace(temporary_name, path)
            replaced.append(path)
    except (OSError, TypeError, ValueError) as error:
        try:
            for path in reversed(replaced):
                original = originals[path]
                if original is None:
                    if path.exists():
                        path.unlink()
                else:
                    descriptor, temporary_name = tempfile.mkstemp(
                        prefix=f".{path.name}.",
                        suffix=".rollback",
                        dir=path.parent,
                    )
                    try:
                        with os.fdopen(descriptor, "wb") as file:
                            file.write(original)
                            file.flush()
                            os.fsync(file.fileno())
                        os.replace(temporary_name, path)
                    finally:
                        if os.path.exists(temporary_name):
                            os.unlink(temporary_name)
        except OSError as rollback_error:
            raise RuntimeError(
                f"Save failed and rollback failed: {rollback_error}"
            ) from error
        raise
    finally:
        for temporary_name in staged.values():
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)


def _load_rule_database(path):
    rules = load_json(path)
    valid, message = validate_tax_rules(rules)
    if not valid:
        raise ValueError(message)
    return rules


def add_rule(new_rule, rule_file=RULE_FILE):
    try:
        rules = _load_rule_database(rule_file)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        return f"Error: Rule database is missing or invalid: {error}"

    valid, message = validate_rule(new_rule, rules)
    if not valid:
        return message

    rules.append(new_rule)
    try:
        save_json(rule_file, rules)
    except (OSError, TypeError, ValueError) as error:
        return f"Error: Could not add rule: {error}"
    return "Rule added."


def update_rule(
    updated_rule,
    rule_file=RULE_FILE,
    history_file=HISTORY_FILE,
):
    try:
        rules = _load_rule_database(rule_file)
        history = load_json(history_file)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        return f"Error: Rule or history file is missing or invalid: {error}"

    if not isinstance(history, list):
        return "Error: Rule history must be a list."
    for item in history:
        if not isinstance(item, dict):
            return "Error: Rule history contains an invalid entry."
        if (
            not isinstance(item.get("rule_id"), str)
            or not isinstance(item.get("previous_version"), dict)
            or not isinstance(item.get("updated_at"), str)
            or not isinstance(item.get("version"), int)
            or isinstance(item.get("version"), bool)
            or item.get("version", 0) < 1
        ):
            return "Error: Rule history contains an invalid entry."

    valid, message = validate_rule(updated_rule)
    if not valid:
        return message

    rule_index = next(
        (
            index
            for index, rule in enumerate(rules)
            if rule["rule_id"] == updated_rule["rule_id"]
        ),
        None,
    )
    if rule_index is None:
        return "Rule ID not found."

    old_rule = rules[rule_index]
    if old_rule == updated_rule:
        return "No changes detected."

    previous_versions = [
        item
        for item in history
        if isinstance(item, dict)
        and item.get("rule_id") == updated_rule["rule_id"]
    ]
    version = max(
        (item.get("version", 0) for item in previous_versions),
        default=0,
    ) + 1
    new_history = history + [{
        "rule_id": old_rule["rule_id"],
        "version": version,
        "previous_version": old_rule,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }]
    rules[rule_index] = updated_rule

    try:
        _commit_json_files({
            Path(rule_file): rules,
            Path(history_file): new_history,
        })
    except (OSError, TypeError, ValueError, RuntimeError) as error:
        return f"Error: Could not update rule: {error}"
    return "Rule updated. Previous version preserved."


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
