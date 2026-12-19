
from tax_lookup import process_company

companies = [
    {
        "company_id": "COMP001",
        "country": "India",
        "entity_type": "company",
        "industry": "IT",
        "annual_turnover": 3000000,
        "state": "Tamil Nadu",
        "supply_type": "services",
        "inter_state_supply": "no",
        "ecommerce": "no",
        "reverse_charge": "no",
        "exclusive_goods_supplier": "yes",
        "eligible_for_goods_threshold": "yes"
    },
    {
        "company_id": "COMP002",
        "country": "Singapore",
        "entity_type": "company",
        "industry": "IT",
        "annual_turnover": 1200000,
        "expected_next_12_months": 1300000
    },
    {
        "company_id": "COMP003",
        "country": "UK",
        "entity_type": "company",
        "industry": "IT",
        "annual_turnover": 100000,
        "last_12_months": 100000,
        "next_30_days": 20000,
        "overseas_business": "no"
    },
    {
        "company_id": "COMP004",
        "country": "UAE",
        "entity_type": "company",
        "industry": "IT",
        "annual_turnover": 500000,
        "last_12_months": 500000,
        "next_30_days": 50000,
        "non_resident": "no",
        "other_party_responsible": "no"
    }
]

print("\n========== ALL COUNTRY TEST RESULTS ==========")

for company in companies:
    result = process_company(company)

    print("\n----------------------------------")
    print("Company:", result.get("company_id"))
    print("Country:", result.get("country"))
    print("Status:", result.get("status"))

    assessment = result.get("assessment", {})

    print("Threshold:", assessment.get("threshold"))
    print("Reasons:", assessment.get("reasons"))

    rule_ids = [
        rule["rule_id"]
        for rule in result.get("rules", [])
    ]

    print("Rules found:", rule_ids)

print("\n========== TEST COMPLETED ==========")
