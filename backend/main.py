import json
from pathlib import Path
from typing import Any, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(
    title="Global Tax AI Agent API",
    description="Backend API for Member 3: serves health checks and tax analysis.",
    version="0.1.0",
)

# Allow Members 5 & 6's frontend to call this API from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Path to Member 1's verified tax rules dataset
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "tax_rules.json"


def load_tax_rules() -> List[dict[str, Any]]:
    if not DATA_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Tax rules dataset (data/tax_rules.json) is unavailable.",
        )
    try:
        with DATA_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("tax_rules.json must contain a list of rules.")
        return data
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read tax rules dataset: {exc}",
        ) from exc


# --- Shared Request & Response Contract (Section 5) ---
class CompanyProfile(BaseModel):
    entity_type: str = Field(..., example="company")
    industry: str = Field(..., example="software services")
    countries: List[str] = Field(..., min_length=1, example=["India", "Singapore"])
    turnover: Optional[float] = Field(default=None, example=None)
    fiscal_year_end: Optional[str] = Field(default=None, example="2026-03-31")


class AnalyzeRequest(BaseModel):
    company_profile: CompanyProfile
    question: str = Field(..., min_length=1, example="Which tax obligations should we check?")


class AnalyzeResponse(BaseModel):
    summary: str
    applies: List[dict[str, Any]] = []
    does_not_apply_or_unknown: List[dict[str, Any]] = []
    deadlines_and_risks: List[dict[str, Any]] = []
    missing_information: List[str] = []
    sources: List[dict[str, Any]] = []
    suggested_actions: List[dict[str, Any]] = []
    limitations: List[str] = []


@app.get("/health")
def health_check() -> dict[str, Any]:
    rules = load_tax_rules()
    return {
        "status": "ok",
        "rules_loaded": len(rules),
    }


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze_tax(request: AnalyzeRequest) -> AnalyzeResponse:
    rules = load_tax_rules()
    profile = request.company_profile

    target_countries = {c.strip().lower() for c in profile.countries}
    matching_rules = [
        r for r in rules if str(r.get("country", "")).strip().lower() in target_countries
    ]

    missing_info: List[str] = []
    if profile.turnover is None:
        missing_info.append(
            "Annual turnover is missing. Please provide turnover amount and currency to confirm registration thresholds."
        )
    if not profile.fiscal_year_end:
        missing_info.append("Fiscal year end date is missing.")

    applies: List[dict[str, Any]] = []
    unknown: List[dict[str, Any]] = []
    deadlines_and_risks: List[dict[str, Any]] = []
    sources: List[dict[str, Any]] = []

    for rule in matching_rules:
        rule_summary = {
            "rule_id": rule.get("rule_id"),
            "country": rule.get("country"),
            "rule_name": rule.get("rule_name"),
            "tax_type": rule.get("tax_type"),
            "reason": "Turnover required to verify applicability."
            if profile.turnover is None
            else "Matched selected operating country (placeholder until Member 2/4 integration).",
        }
        if profile.turnover is None:
            unknown.append(rule_summary)
        else:
            applies.append(rule_summary)

        if rule.get("filing_deadline") or rule.get("penalty_terms"):
            deadlines_and_risks.append(
                {
                    "rule_id": rule.get("rule_id"),
                    "country": rule.get("country"),
                    "filing_deadline": rule.get("filing_deadline"),
                    "penalty_terms": rule.get("penalty_terms"),
                }
            )

        if rule.get("official_source_url"):
            sources.append(
                {
                    "rule_id": rule.get("rule_id"),
                    "country": rule.get("country"),
                    "url": rule.get("official_source_url"),
                    "last_verified": rule.get("last_verified"),
                }
            )

    suggested_actions: List[dict[str, Any]] = []
    if matching_rules:
        first_rule = matching_rules[0]
        suggested_actions.append(
            {
                "title": f"Review {first_rule.get('rule_name', 'tax rule')} applicability",
                "jurisdiction": first_rule.get("country"),
                "due_date": first_rule.get("filing_deadline"),
                "rationale": "Draft reminder created from matched dataset rule. Human confirmation required before saving.",
                "source_rule_id": first_rule.get("rule_id"),
                "status": "draft",
            }
        )

    return AnalyzeResponse(
        summary=(
            f"Found {len(matching_rules)} rule(s) matching {', '.join(profile.countries)} "
            f"for your question: '{request.question}'."
        ),
        applies=applies,
        does_not_apply_or_unknown=unknown,
        deadlines_and_risks=deadlines_and_risks,
        missing_information=missing_info,
        sources=sources,
        suggested_actions=suggested_actions,
        limitations=[
            "Hackathon prototype only — not certified tax, legal, or accounting advice.",
            "Currently using direct tax_rules.json stub; ready to wire Member 2 lookup tools and Member 4 AI agent.",
        ],
    )
