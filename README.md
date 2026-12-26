# Global Tax Agent

Six-member Global Tax Artificial Intelligence Agent hackathon prototype.

## Tax rules

Rules live in `data/tax_rules.json`. The lookup module reads and validates the
file on every lookup; additions, edits, and deletions are visible without a
Python code change. Rule IDs must be unique. Keep the existing required rule
fields and set `applicability.conditions` to a list. A structured condition
has a `field` (company profile key), one of `greater_than`, `less_than`,
`equal_to`, `greater_than_or_equal`, `less_than_or_equal`, or `not_equal_to`
as its `operator`, and a typed scalar `value`. Descriptive string conditions
are retained and reported for further assessment rather than guessed at.
When a rule has multiple structured conditions, all must match.

Use `backend.tools.rule_updater.add_rule(rule)` to add a rule and
`backend.tools.rule_updater.update_rule(rule)` to update an existing rule by
its ID. Updates preserve the previous version in `data/rule_history.json`.
Retrieval helpers in `backend.tools.tax_lookup` expose rules by country, tax
type, country plus tax type, or rule ID, as well as the current country and tax
type lists.

Structured conditions screen applicability only; they do not calculate
corporate tax payable. The existing India, Singapore, UK, and UAE GST/VAT
screeners remain as compatibility fallbacks for the current descriptive rules.

## Run and test

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe backend\main.py
$env:PYTHONPATH = "$PWD\backend\tools;$PWD\backend;$PWD"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

`backend\main.py` reads `company_profile.json` from the repository root.
