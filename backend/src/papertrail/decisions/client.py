import json
from functools import lru_cache

from google import genai

from papertrail.config import GEMINI_API_KEY, GEMINI_DECISION_MODEL


class GeminiDecisionClient:
    def __init__(self, model: str | None = None) -> None:
        self.client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options={"api_version": "v1beta"},
        )
        self.model = model or GEMINI_DECISION_MODEL

    def decide(self, payload: dict, questions: dict):
        return self.client.decisions.create(
            model=self.model,
            input=json.dumps(payload, ensure_ascii=False),
            questions=questions,
        )


@lru_cache(maxsize=2)
def get_decision_client(model: str | None = None) -> GeminiDecisionClient:
    return GeminiDecisionClient(model)
