import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.main import run_tax_agent
from backend.tools import tax_lookup
from backend.tools.rule_updater import add_rule, update_rule


class DynamicRuleEngineTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.rules_path = Path(self.temporary_directory.name) / "tax_rules.json"
        self.history_path = Path(self.temporary_directory.name) / "rule_history.json"
        self.rules_path.write_text(
            json.dumps(tax_lookup.load_tax_rules(), indent=2),
            encoding="utf-8",
        )
        self.history_path.write_text("[]", encoding="utf-8")
        patcher = patch.object(tax_lookup, "TAX_RULES_FILE", self.rules_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def make_rule(
        rule_id="MX-LEVY-001",
        country="Mexico",
        tax_type="Digital Services Levy",
        conditions=None,
    ):
        return {
            "rule_id": rule_id,
            "country": country,
            "rule_name": "Digital services levy screening",
            "tax_type": tax_type,
            "applicability": {
                "entity_type": "company",
                "conditions": conditions or [{
                    "field": "annual_revenue",
                    "operator": "greater_than",
                    "value": 1000,
                    "data_type": "number",
                }],
            },
            "filing_deadline": "See official guidance",
            "penalty_terms": "See official guidance",
            "official_source_url": "https://example.invalid/rule",
            "last_verified": "2026-01-01",
        }

    def test_existing_eight_rules_and_dynamic_retrieval(self):
        self.assertEqual(len(tax_lookup.load_tax_rules()), 8)
        self.assertEqual(
            sum(
                len(tax_lookup.get_country_rules(country))
                for country in tax_lookup.get_available_countries()
            ),
            8,
        )

        ninth_rule = self.make_rule()
        self.assertEqual(add_rule(ninth_rule, self.rules_path), "Rule added.")
        self.assertEqual(
            tax_lookup.get_rule_by_id(ninth_rule["rule_id"])["country"],
            "Mexico",
        )
        self.assertEqual(
            len(tax_lookup.get_rules_by_country_and_tax_type(
                "Mexico",
                "Digital Services Levy",
            )),
            1,
        )
        self.assertEqual(
            len(tax_lookup.get_rules_by_tax_type("Digital Services Levy")),
            1,
        )
        self.assertIn("Mexico", tax_lookup.get_available_countries())
        self.assertIn(
            "Digital Services Levy",
            tax_lookup.get_available_tax_types(),
        )

    def test_reloads_rule_file_after_rules_are_deleted(self):
        rule = self.make_rule()
        self.assertEqual(add_rule(rule, self.rules_path), "Rule added.")
        rules = tax_lookup.load_tax_rules()
        rules = [item for item in rules if item["rule_id"] != rule["rule_id"]]
        self.rules_path.write_text(json.dumps(rules), encoding="utf-8")
        self.assertIsNone(tax_lookup.get_rule_by_id(rule["rule_id"]))

    def test_update_preserves_previous_version(self):
        original_rules = tax_lookup.load_tax_rules()
        updated_rule = dict(original_rules[0])
        updated_rule["rule_name"] = "Updated GST rule name"

        result = update_rule(
            updated_rule,
            rule_file=self.rules_path,
            history_file=self.history_path,
        )

        self.assertEqual(result, "Rule updated. Previous version preserved.")
        history = json.loads(self.history_path.read_text(encoding="utf-8"))
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["version"], 1)
        self.assertEqual(history[0]["previous_version"], original_rules[0])

    def test_failed_two_file_update_rolls_back_rule_data(self):
        original_rules = self.rules_path.read_text(encoding="utf-8")
        updated_rule = dict(tax_lookup.load_tax_rules()[0])
        updated_rule["rule_name"] = "Update that must roll back"
        with patch(
            "backend.tools.rule_updater.os.replace",
            side_effect=[None, PermissionError("simulated save failure"), None],
        ):
            result = update_rule(
                updated_rule,
                rule_file=self.rules_path,
                history_file=self.history_path,
            )

        self.assertIn("Could not update rule", result)
        self.assertEqual(
            self.rules_path.read_text(encoding="utf-8"),
            original_rules,
        )
        self.assertEqual(self.history_path.read_text(encoding="utf-8"), "[]")

    def test_retrieval_by_country_tax_type_and_id(self):
        gst_rules = tax_lookup.get_rules_by_country_and_tax_type(
            "India",
            "Goods and Services Tax (GST)",
        )
        self.assertEqual(len(gst_rules), 1)
        self.assertEqual(
            tax_lookup.get_rule_by_id(gst_rules[0]["rule_id"]),
            gst_rules[0],
        )

    def test_supported_operators(self):
        matching_values = {
            "greater_than": 11,
            "less_than": 9,
            "equal_to": 10,
            "greater_than_or_equal": 10,
            "less_than_or_equal": 10,
            "not_equal_to": 11,
        }
        for condition_operator, actual in matching_values.items():
            with self.subTest(operator=condition_operator):
                rule = self.make_rule(conditions=[{
                    "field": "amount",
                    "operator": condition_operator,
                    "value": 10,
                }])
                result = tax_lookup.evaluate_rule(rule, {"amount": actual})
                self.assertEqual(result["status"], "Potentially applicable")
                self.assertTrue(result["conditions"][0]["matched"])

    def test_missing_and_invalid_profile_values_require_review(self):
        rule = self.make_rule()
        missing = tax_lookup.evaluate_rule(rule, {})
        self.assertEqual(missing["status"], "Further assessment required")
        self.assertIn("annual_revenue", missing["needs_review"][0])

        invalid = tax_lookup.evaluate_rule(
            rule,
            {"annual_revenue": {"not": "numeric"}},
        )
        self.assertEqual(invalid["status"], "Further assessment required")

    def test_descriptive_conditions_require_review(self):
        rule = self.make_rule(conditions=["Applies to qualifying businesses"])
        result = tax_lookup.evaluate_rule(rule, {})
        self.assertEqual(result["status"], "Further assessment required")
        self.assertIn(
            "human assessment",
            result["needs_review"][0],
        )

    def test_invalid_rule_and_duplicate_id_are_rejected_without_writes(self):
        original = self.rules_path.read_text(encoding="utf-8")
        invalid = self.make_rule(conditions=[{
            "field": "amount",
            "operator": "approximately",
            "value": 10,
        }])
        self.assertIn("unsupported operator", add_rule(invalid, self.rules_path))
        self.assertEqual(self.rules_path.read_text(encoding="utf-8"), original)

        duplicate = self.make_rule(
            rule_id=tax_lookup.load_tax_rules()[0]["rule_id"],
        )
        self.assertIn("Duplicate rule_id", add_rule(duplicate, self.rules_path))
        self.assertEqual(self.rules_path.read_text(encoding="utf-8"), original)

        self.assertIn(
            "unsupported operator",
            update_rule(
                invalid,
                rule_file=self.rules_path,
                history_file=self.history_path,
            ),
        )
        self.assertEqual(self.rules_path.read_text(encoding="utf-8"), original)
        self.assertEqual(self.history_path.read_text(encoding="utf-8"), "[]")

    def test_invalid_database_structure_is_rejected(self):
        invalid = self.make_rule(conditions=[{
            "field": "amount",
            "operator": "equal_to",
        }])
        valid, message = tax_lookup.validate_rule(invalid)
        self.assertFalse(valid)
        self.assertIn("scalar", message)

        self.rules_path.write_text(json.dumps({"rules": []}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must be a list"):
            tax_lookup.load_tax_rules()

    def test_new_country_and_tax_type_are_evaluated_from_json(self):
        rule = self.make_rule()
        self.assertEqual(add_rule(rule, self.rules_path), "Rule added.")
        result = tax_lookup.process_company({
            "company_id": "MEX-001",
            "country": "Mexico",
            "annual_revenue": 1500,
        })
        self.assertEqual(result["status"], "Potentially applicable - verify registration requirement")
        self.assertEqual(result["rule_assessments"][0]["status"], "Potentially applicable")
        self.assertEqual(result["rules"][0]["rule_id"], "MX-LEVY-001")

    def test_extra_tax_fields_are_returned_without_interpretation(self):
        rule = self.make_rule(
            rule_id="MX-CIT-001",
            tax_type="Corporate Income Tax",
            conditions=["See the official eligibility requirements"],
        )
        rule["tax_rate"] = "Source-supplied rate"
        rule["payment_deadline"] = "Source-supplied payment deadline"
        self.assertEqual(add_rule(rule, self.rules_path), "Rule added.")

        result = tax_lookup.process_company({"country": "Mexico"})
        returned_rule = result["rules"][0]
        self.assertEqual(returned_rule["tax_rate"], "Source-supplied rate")
        self.assertEqual(
            returned_rule["payment_deadline"],
            "Source-supplied payment deadline",
        )
        self.assertEqual(result["status"], "Further assessment required")

    def test_legacy_gst_screening_remains_active(self):
        result = tax_lookup.process_company({
            "company_id": "IND-001",
            "country": "India",
            "annual_turnover": 3000000,
            "state": "Tamil Nadu",
            "supply_type": "services",
        })
        self.assertEqual(result["assessment"]["threshold"], 2000000)
        self.assertIn("Potentially liable", result["status"])

    def test_corporate_tax_rules_are_not_gst_screened(self):
        rules = tax_lookup.get_compliance_result({"country": "India"})
        corporate = next(
            rule for rule in rules
            if rule["tax_type"] == "Corporate Income Tax"
        )
        self.assertIn("filing_deadline", corporate)
        assessment = next(
            item
            for item in tax_lookup.process_company({
                "country": "India",
                "annual_turnover": 3000000,
                "state": "Tamil Nadu",
                "supply_type": "services",
            })["rule_assessments"]
            if item["tax_type"] == "Corporate Income Tax"
        )
        self.assertTrue(assessment["is_corporate_tax"])
        self.assertEqual(assessment["status"], "Further assessment required")

    def test_existing_run_tax_agent_interface(self):
        result = run_tax_agent({
            "company_id": "INTEGRATION-1",
            "country": "India",
            "annual_turnover": 3000000,
            "state": "Tamil Nadu",
            "supply_type": "services",
        })
        self.assertEqual(result["company_id"], "INTEGRATION-1")
        self.assertEqual(result["rules"][0]["country"], "India")


if __name__ == "__main__":
    unittest.main()
