# AI Agent Module (Member 4)

Connects the language model to the read-only tax lookup tools and controls how it answers.

| File | Purpose |
|---|---|
| `backend/agent.py` | `run_agent()` entry point, safety checks, model tool-loop, response assembly |
| `backend/tools/agent_tools.py` | The read-only tools the agent may call, conflict detection, draft-action builder |
| `tests/test_agent.py` | 40 offline tests (no API key or network needed) |
| `.env.example` | Template for the backend API key (the real `.env` is git-ignored) |

## For Member 3 - connecting the endpoint

```python
from agent import run_agent          # if running from backend/   (use backend.agent from the repo root)

@app.post("/analyze")
def analyze(request: AnalyzeRequest):   # plain `def`: run_agent blocks while the model runs
    return run_agent(request.model_dump())
```

* **Input:** `{"company_profile": {...}, "question": "..."}` - exactly what `frontend/app.js` sends
  (`countries`, `turnover`, `fiscal_year_end`, optional `country_details` per country).
* **Output:** the 8 contract fields - `summary`, `applies`, `does_not_apply_or_unknown`,
  `deadlines_and_risks`, `missing_information`, `sources`, `suggested_actions`, `limitations` -
  plus `opportunities` (always `[]`) and `_safety_notices`, which the frontend already understands.
* `run_agent` does not raise for expected problems. It returns a safe structured response instead,
  so the endpoint can always return HTTP 200 with it. Reject malformed JSON/schema errors yourself (422).
* The frontend needs CORS enabled on the server.

## How it works

1. **Safety checks first** (no model involved): typed "yes" (T7), filing/payment requests (T4),
   instruction-like text in the profile or question (T6).
2. **Tools** (all read-only, the company profile is bound on the server so the model cannot change it):
   `search_tax_rules`, `check_company_applicability`, `get_deadlines`, `draft_reminder`.
3. **Model loop:** the model decides which tools to call - at most **5 rounds** - then writes a short summary.
4. **Assembly in code:** `applies`, `deadlines_and_risks`, `sources`, `missing_information` and
   `suggested_actions` are built from tool results, never from model text. Every country selected is
   screened even if the model skipped it.
5. **Grounding check:** a summary containing a number that is not in the verified records or the user's own
   input is withheld and replaced by a plain summary.

## What happens when something fails

| Situation | Behaviour |
|---|---|
| No `ANTHROPIC_API_KEY`, model error, or 5-round limit | Response built from lookup results only; a limitation explains why |
| `data/tax_rules.json` missing/corrupt (T5) | "Data unavailable" summary, all sections empty, no tax content invented |
| Missing company facts (T2) | Listed in `missing_information`; rule shown as **Cannot determine**; nothing assumed |
| Conflicting records for one `rule_id` (T3) | Both records shown, status "Conflicting sources", **not resolved**; neither figure used for screening |
| Unsupported country | Reported as "Cannot determine" |

## Wording of statuses

* **Potentially liable / Potentially applies** - a trigger was found or the entity type matches; verify at the source.
* **No threshold trigger identified** - the figures given do not reach the threshold (this is *not* "does not apply").
* **Cannot determine** - facts are missing, or the rule needs verification.

## Configuration

Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. The key is read only on the backend and is never
sent to the frontend. Optional: `AGENT_MODEL` (default `claude-sonnet-5-5`). The model provider is isolated in
`_default_client()` and `_run_model()` in `agent.py`, so switching provider only touches those two functions.

## Run the tests

```
pip install -r requirements.txt
python -m pytest tests/test_agent.py -v
```

Try it without a key (uses the lookup-only fallback): `python backend/agent.py`

## Known limitations and notes for other members

* **Member 2:** `backend/tools/tax_lookup.py` loads `tax_rules.json` from `backend/tools/`, but the file is in
  `data/`, so `process_company()` / `get_country_rules()` raise `FileNotFoundError`. The agent works around this
  (it reads `data/tax_rules.json` itself and calls only the pure `check_*` / `validate_company_profile`
  functions), but the lookup module itself needs a path fix, e.g.
  `Path(__file__).resolve().parents[2] / "data" / "tax_rules.json"`.
* The screening thresholds (e.g. GBP 90,000) are hard-coded in `tax_lookup.py`, not read from the JSON, so a
  change to the dataset does not change the screening. Conflicts are therefore caught at the data level.
* Corporate-tax rules are screened by entity type only (there is no threshold logic for them yet).
* Deadlines are shown as published text; dates are not calculated from `fiscal_year_end`.
* Preliminary screening only - not tax, legal or accounting advice.
