import json
from pathlib import Path
from typing import Any, List, Optional, Union

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from backend.agent import run_agent

app = FastAPI(
    title="Global Tax AI Agent API",
    description="Backend API for Member 3: serves health checks and tax analysis.",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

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


class CompanyProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    entity_type: Optional[str] = "company"
    industry: Optional[str] = None
    countries: List[str] = Field(..., min_length=1)
    turnover: Optional[Union[dict[str, Any], float]] = None
    fiscal_year_end: Optional[str] = None
    company_id: Optional[str] = None
    country_details: Optional[dict[str, Any]] = None


class AnalyzeRequest(BaseModel):
    company_profile: CompanyProfile
    question: str = Field(..., min_length=1)


@app.get("/health")
def health_check() -> dict[str, Any]:
    rules = load_tax_rules()
    return {
        "status": "ok",
        "rules_loaded": len(rules),
    }

@app.post("/analyze")
def analyze_tax(request: AnalyzeRequest) -> dict[str, Any]:
    return run_agent(request.model_dump())