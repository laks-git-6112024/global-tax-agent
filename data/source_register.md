# Official Tax Source Register

This register records every official government source used to populate `data/tax_rules.json`.

| Rule ID | Source Title | Official URL | Jurisdiction | What It Supports | Date Checked |
| :--- | :--- | :--- | :--- | :--- | :--- |
| IN-GST-001 | Registration under GST Law (GST Council Official Flyer) | https://gstcouncil.gov.in/sites/default/files/e-version-gst-flyers/Registration_under_GST_Law_new.pdf | India | Mandatory GST registration turnover thresholds, compulsory registration categories, and 30-day registration timeline | 2026-12-13 |
| SG-GST-001 | Do I need to register for GST (IRAS) | https://www.iras.gov.sg/taxes/goods-services-tax-(gst)/gst-registration-deregistration/do-i-need-to-register-for-gst | Singapore | Compulsory SGD 1 million retrospective/prospective GST thresholds and filing deadlines | 2026-12-13 |
| UK-VAT-001 | When to register for VAT (GOV.UK / HMRC) | https://www.gov.uk/register-for-vat | United Kingdom | GBP 90,000 VAT threshold, non-UK supplier rule, deadlines, and late registration penalty summary | 2026-12-13 |
| UAE-VAT-001 | Value Added Tax (VAT) Registration (Federal Tax Authority) & Executive Regulation of Federal Decree-Law No. 8 of 2017 | https://tax.gov.ae/en/services/vat.registration.aspx | United Arab Emirates | Mandatory AED 375,000 VAT threshold, non-resident rule, and 30-day registration deadline | 2026-12-13 |
| IN-CIT-001 | Domestic Company Return & Tax Slabs (Income Tax Department) | https://www.incometax.gov.in/iec/foportal/help/company/return-applicable | India | Form ITR-6 applicability, domestic corporate tax slabs, and 31 Oct / 30 Nov filing deadlines | 2026-12-19 |
| SG-CIT-001 | Corporate Income Tax Filing Season 2026 (IRAS) | https://www.iras.gov.sg/taxes/corporate-income-tax/basics-of-corporate-income-tax/corporate-income-tax-filing-season-2026 | Singapore | Annual 30 November e-Filing deadline, 17% rate, and late-filing penalties | 2026-12-19 |
| UK-CT-001 | Company Tax Returns: Overview (GOV.UK / HMRC) | https://www.gov.uk/company-tax-returns | United Kingdom | 12-month Company Tax Return deadline, 9 months + 1 day payment deadline, and late filing penalty | 2026-12-19 |
| UAE-CT-001 | Corporate Tax Returns Guide (Federal Tax Authority) | https://tax.gov.ae/datafolder/Files/Guides/CT/CT-Returns-EN-11-11-2024.pdf | United Arab Emirates | 9-month Corporate Tax Return filing/settlement deadline and 9% rate above AED 375,000 | 2026-12-19 |
---

## Field Guide and Data Limitations (Handoff Notes for Member 2)

* **`rule_id`**: Unique identifier formatted as `COUNTRY-TAXTYPE-NUMBER` (e.g., `IN-GST-001`, `SG-GST-001`).
* **`country`**: Exact country name string (`India`, `Singapore`, `United Kingdom`, `United Arab Emirates`).
* **`applicability.conditions`**: List of plain-English conditions that trigger the tax rule. If the user's company profile omits turnover or operating details, lookup functions must return `unknown` rather than guessing.
* **`filing_deadline`**: Verified registration or filing deadline string, or `null` if not verified.
* **`penalty_terms`**: Verified penalty summary, or `"unknown"` if the cited official page does not specify an exact penalty.
* **Scope Limitation**: This starter dataset covers indirect tax (GST/VAT) registration thresholds for standard companies across all four jurisdictions. Corporate income tax rules will be added in the next update. Not certified tax or legal advice.