from typing import Literal

from pydantic import BaseModel, Field


class IntentDecision(BaseModel):
    task_type: Literal[
        "general_qa",
        "literature_research",
        "document_qa",
        "data_analysis",
        "coding",
        "other",
    ]
    task_confidence: float = Field(ge=0.0, le=1.0)
    needs_current_web: bool | None = None
    web_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_workspace_sources: bool | None = None
    workspace_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_calculation: bool | None = None
    calculation_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    complexity: float = Field(default=0.0, ge=0.0, le=1.0)
    decision_probabilities: dict = Field(default_factory=dict)
    requires_clarification: bool = False
    decision_model: str | None = None
    decision_model_used: bool = False
    decision_status: Literal[
        "used",
        "disabled",
        "routing_disabled",
        "no_api_key",
        "fallback",
        "manual_mode",
    ] = "fallback"
