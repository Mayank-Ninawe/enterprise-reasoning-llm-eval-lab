from pydantic import BaseModel


class OverviewResponse(BaseModel):
    total_cases: int
    draft_cases: int
    submitted_cases: int
    awaiting_analysis_cases: int
    total_documents: int
    total_policies: int
    evidence_accuracy: None = None
    exact_match_accuracy: None = None