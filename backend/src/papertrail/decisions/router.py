import logging
import re

from papertrail.config import (
    GEMINI_API_KEY,
    GEMINI_DECISION_MODEL,
    GEMINI_DECISION_MODELS,
    GEMINI_DECISION_ROUTING_ENABLED,
    GEMINI_DECISIONS_ENABLED,
    PAPERTRAIL_DECISION_MIN_CONFIDENCE,
    PAPERTRAIL_DECISION_NO_THRESHOLD,
    PAPERTRAIL_DECISION_YES_THRESHOLD,
)
from papertrail.decisions.client import get_decision_client
from papertrail.decisions.questions import QUESTIONS
from papertrail.decisions.schemas import IntentDecision

logger = logging.getLogger(__name__)


def _get(answer: object, name: str, default=None):
    if isinstance(answer, dict):
        return answer.get(name, default)
    return getattr(answer, name, default)


def _interpret_boolean(answer: object) -> tuple[bool | None, float]:
    probability = float(_get(answer, "noul", 0.0) or 0.0)
    confidence = float(_get(answer, "confidence", 0.0) or 0.0)
    if (
        probability >= PAPERTRAIL_DECISION_YES_THRESHOLD
        and confidence >= PAPERTRAIL_DECISION_MIN_CONFIDENCE
    ):
        return True, confidence
    if (
        probability <= PAPERTRAIL_DECISION_NO_THRESHOLD
        and confidence >= PAPERTRAIL_DECISION_MIN_CONFIDENCE
    ):
        return False, confidence
    return None, confidence


def _fallback(query: str, decision_model: str, status: str = "fallback") -> dict:
    text = query.lower()
    if re.search(
        r"\b(paper|papers|author|literature|research|retrieval|generation|study|studies|graph|citation)\b",
        text,
    ):
        task_type = "literature_research"
    elif re.search(r"\b(csv|excel|spreadsheet|dataset|correlation|chart|analy[s]e|analysis)\b", text):
        task_type = "data_analysis"
    elif re.search(r"\b(document|pdf|docx|report|uploaded|file)\b", text):
        task_type = "document_qa"
    elif re.search(r"\b(code|python|function|bug|debug|programming|javascript|typescript)\b", text):
        task_type = "coding"
    else:
        task_type = "general_qa"
    return {
        "task_type": task_type,
        "task_confidence": 0.0,
        "needs_current_web": None,
        "web_confidence": 0.0,
        "needs_workspace_sources": None,
        "workspace_confidence": 0.0,
        "needs_calculation": task_type == "data_analysis",
        "calculation_confidence": 0.0,
        "complexity": 0.5,
        "decision_probabilities": {},
        "requires_clarification": False,
        "decision_model": decision_model,
        "decision_model_used": False,
        "decision_status": status,
    }


def classify_intent(
    query: str,
    history: list[dict[str, str]] | None = None,
    decision_model: str | None = None,
) -> dict:
    selected_model = decision_model or GEMINI_DECISION_MODEL
    if selected_model not in GEMINI_DECISION_MODELS:
        raise ValueError(f"Unsupported Gemini decision model: {selected_model}")
    if not GEMINI_DECISIONS_ENABLED:
        return _fallback(query, selected_model, "disabled")
    if not GEMINI_DECISION_ROUTING_ENABLED:
        return _fallback(query, selected_model, "routing_disabled")
    if not GEMINI_API_KEY:
        return _fallback(query, selected_model, "no_api_key")

    try:
        response = get_decision_client(selected_model).decide(
            payload={"query": query, "recent_conversation": (history or [])[-4:]},
            questions=QUESTIONS,
        )
        answers = getattr(response, "answers", response)
        if isinstance(answers, dict):
            task = answers.get("task_type")
            web = answers.get("needs_current_web")
            workspace = answers.get("needs_workspace_sources")
            calculation = answers.get("needs_calculation")
            complexity = answers.get("complexity")
        else:
            task = _get(answers, "task_type")
            web = _get(answers, "needs_current_web")
            workspace = _get(answers, "needs_workspace_sources")
            calculation = _get(answers, "needs_calculation")
            complexity = _get(answers, "complexity")

        task_choice = _get(task, "choice", "other")
        task_confidence = float(_get(task, "confidence", 0.0) or 0.0)
        if task_choice not in {"general_qa", "literature_research", "document_qa", "data_analysis", "coding", "other"}:
            task_choice = "other"

        web_value, web_confidence = _interpret_boolean(web)
        workspace_value, workspace_confidence = _interpret_boolean(workspace)
        calculation_value, calculation_confidence = _interpret_boolean(calculation)
        complexity_score = float(_get(complexity, "score", 0.0) or 0.0)

        probabilities = {
            "task_type": _get(task, "probabilities", {}),
            "web": _get(web, "noul", None),
            "workspace": _get(workspace, "noul", None),
            "calculation": _get(calculation, "noul", None),
        }
        requires_clarification = (
            task_confidence < PAPERTRAIL_DECISION_MIN_CONFIDENCE
            or task_choice == "other"
        )
        result = IntentDecision(
            task_type=task_choice,
            task_confidence=task_confidence,
            needs_current_web=web_value,
            web_confidence=web_confidence,
            needs_workspace_sources=workspace_value,
            workspace_confidence=workspace_confidence,
            needs_calculation=calculation_value,
            calculation_confidence=calculation_confidence,
            complexity=complexity_score,
            decision_probabilities=probabilities,
            requires_clarification=requires_clarification,
            decision_model=selected_model,
            decision_model_used=True,
            decision_status="used",
        )
        return result.model_dump()
    except Exception as error:
        logger.warning(
            "Gemini decision model %s unavailable; using heuristic fallback: %s",
            selected_model,
            error,
        )
        return _fallback(query, selected_model)
