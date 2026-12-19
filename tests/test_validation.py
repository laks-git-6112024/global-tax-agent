
from tax_lookup import process_company

test_company = {
    "company_id": "TEST001",
    "country": "Singapore",
    "annual_turnover": -50000
}

result = process_company(test_company)

print("\nVALIDATION TEST RESULT")
print("----------------------")
print("Status:", result["status"])

for error in result["errors"]:
    print("-", error)
