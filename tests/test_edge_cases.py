
from tax_lookup import process_company

tests = [
    {
        "name": "UK alias test",
        "company": {
            "company_id": "TEST01",
            "country": "UK",
            "last_12_months": 50000,
            "next_30_days": 10000,
            "overseas_business": "no"
        },
        "expected": "Potentially valid"
    },
    {
        "name": "UAE alias test",
        "company": {
            "company_id": "TEST02",
            "country": "UAE",
            "non_resident": "no",
            "other_party_responsible": "no",
            "last_12_months": 200000,
            "next_30_days": 10000
        },
        "expected": "Potentially valid"
    },
    {
        "name": "Missing information test",
        "company": {
            "company_id": "TEST03",
            "country": "Singapore",
            "annual_turnover": 500000
        },
        "expected": "Invalid or incomplete profile"
    },
    {
        "name": "Unsupported country test",
        "company": {
            "company_id": "TEST04",
            "country": "Canada"
        },
        "expected": "Invalid or incomplete profile"
    }
]

print("\n========== EDGE CASE TESTING ==========")

for test in tests:

    result = process_company(test["company"])

    status = result.get("status", result.get("error", ""))

    if test["expected"] == "Potentially valid":
        passed = status == "No threshold trigger identified - verify other conditions"
    else:
        passed = test["expected"] in status

    print("\nTest:", test["name"])
    print("Result:", status)
    print("Test:", "PASSED" if passed else "FAILED")

print("\n========== TESTING COMPLETED ==========")
