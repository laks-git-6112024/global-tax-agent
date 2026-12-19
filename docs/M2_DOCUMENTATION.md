Tax Rule Lookup and Applicability Module

1. Responsibility
Developed the tax rule database, rule retrieval system, applicability screening, input validation and rule version management for the AI Tax Compliance Agent.

2. Supported Countries
- India – GST
- Singapore – GST
- United Kingdom – VAT
- UAE – VAT

3. Main Files

| File | Purpose |
|---|---|
| tax_rules.json | Stores tax rules |
| tax_lookup.py | Retrieves rules and checks applicability |
| rule_updater.py | Updates rules and maintains version history |
| rule_history.json | Stores previous rule versions |
| main.py | Provides the integration interface |

4. Integration

Other modules can access the tax screening functionality using:

```python
from main import run_tax_agent

result = run_tax_agent(company_profile)
```

The function accepts one company profile and returns its preliminary tax assessment.

5. Output
The result includes:
- Company ID
- Country
- Assessment status
- Threshold information
- Reasons for the assessment
- Matching tax rule IDs

6. Testing
The following tests have been completed:
- All four country tests
- Input validation tests
- Country alias tests
- Missing information tests
- Unsupported country tests
- Rule update and version history tests
- Integration interface test

All currently executed tests passed.

7. Limitations
- The prototype currently contains one threshold rule per country.
- It does not cover every tax registration condition.
- Assessments are preliminary screening results, not legal tax conclusions.
- Rule updates require an externally supplied updated rule; automatic government-source monitoring is not implemented in this module.
