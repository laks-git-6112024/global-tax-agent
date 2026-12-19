
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "__pycache__"))

from main import run_tax_agent

company = {
    "company_id": "TEST100",
    "country": "India",
    "annual_turnover": 3000000,
    "state": "Tamil Nadu",
    "supply_type": "services"
}

result = run_tax_agent(company)

print("\nINTEGRATION TEST")
print("----------------")

print("Company:", result.get("company_id"))
print("Status:", result.get("status"))
print(
    "Rules:",
    [rule.get("rule_id") for rule in result.get("rules", [])]
)

if result.get("company_id") == "TEST100":
    print("\nINTEGRATION TEST PASSED")
else:
    print("\nINTEGRATION TEST FAILED")
