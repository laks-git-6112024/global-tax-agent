
import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from backend.tools.tax_lookup import process_company

def run_tax_agent(company):

    result = process_company(company)

    return result


if __name__ == "__main__":

    profile_path = PROJECT_DIR / "company_profile.json"
    with open(profile_path, "r", encoding="utf-8") as file:
        company = json.load(file)

    result = run_tax_agent(company)

    print("\nFINAL TAX AGENT OUTPUT")
    print(json.dumps(result, indent=4))
