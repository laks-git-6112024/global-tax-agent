import json
import tempfile
import unittest
from pathlib import Path

from backend.tools import tax_lookup
from backend.tools.rule_updater import update_rule


class RuleUpdateTests(unittest.TestCase):
    def test_update_preserves_history_using_temporary_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            rules_path = Path(temporary_directory) / "tax_rules.json"
            history_path = Path(temporary_directory) / "rule_history.json"
            original_rules = tax_lookup.load_tax_rules()
            rules_path.write_text(
                json.dumps(original_rules, indent=2),
                encoding="utf-8",
            )
            history_path.write_text("[]", encoding="utf-8")

            updated_rule = dict(original_rules[0])
            updated_rule["rule_name"] = "Temporary update test"
            result = update_rule(
                updated_rule,
                rule_file=rules_path,
                history_file=history_path,
            )

            self.assertEqual(
                result,
                "Rule updated. Previous version preserved.",
            )
            updated_rules = json.loads(rules_path.read_text(encoding="utf-8"))
            history = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertEqual(updated_rules[0]["rule_name"], "Temporary update test")
            self.assertEqual(history[0]["previous_version"], original_rules[0])


if __name__ == "__main__":
    unittest.main()
