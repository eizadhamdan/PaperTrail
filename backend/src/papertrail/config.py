# Configuration & environment variables
import json
import os
import secrets
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"
APP_SECRET_KEYS = (
    "PAPERTRAIL_AUTOMATION_KEY",
    "PAPERTRAIL_WEBHOOK_TOKEN",
)

load_dotenv(ENV_FILE)


def ensure_app_keys(env_file: Path = ENV_FILE) -> bool:
    """Generate and persist missing PaperTrail-owned secrets."""
    load_dotenv(env_file, override=False)
    generated = {
        name: secrets.token_urlsafe(32)
        for name in APP_SECRET_KEYS
        if not os.getenv(name, "").strip()
    }
    if not generated:
        return False

    existing = env_file.read_text(encoding="utf-8") if env_file.exists() else ""
    descriptor = os.open(
        env_file,
        os.O_CREAT | os.O_APPEND | os.O_WRONLY,
        0o600,
    )
    with os.fdopen(descriptor, "a", encoding="utf-8") as env:
        if existing and not existing.endswith(("\n", "\r")):
            env.write("\n")
        for name, value in generated.items():
            env.write(f"{name}={value}\n")

    if os.name != "nt":
        os.chmod(env_file, 0o600)
    os.environ.update(generated)
    return True


GEMINI_MODELS_FILE = Path(__file__).with_name("gemini_models.json")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_DECISION_MODELS = ("gemini-decision-1", "gemini-decision-2")
GEMINI_DECISION_MODEL = os.getenv("GEMINI_DECISION_MODEL", "gemini-decision-2")
GEMINI_DECISIONS_ENABLED = os.getenv("GEMINI_DECISIONS_ENABLED", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
GEMINI_DECISION_ROUTING_ENABLED = os.getenv(
    "GEMINI_DECISION_ROUTING_ENABLED", "true"
).strip().lower() in {"1", "true", "yes", "on"}
PAPERTRAIL_DECISION_MIN_CONFIDENCE = float(
    os.getenv("PAPERTRAIL_DECISION_MIN_CONFIDENCE", "0.65")
)
PAPERTRAIL_DECISION_YES_THRESHOLD = float(
    os.getenv("PAPERTRAIL_DECISION_YES_THRESHOLD", "0.75")
)
PAPERTRAIL_DECISION_NO_THRESHOLD = float(
    os.getenv("PAPERTRAIL_DECISION_NO_THRESHOLD", "0.25")
)
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-small-en-v1.5")
VERIFY_CLAIMS = os.getenv("PAPERTRAIL_VERIFY_CLAIMS", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEFAULT_AGENT_MODE = os.getenv("PAPERTRAIL_AGENT_MODE", "router").strip().lower()
REACT_MODEL = os.getenv("PAPERTRAIL_REACT_MODEL")


class GeminiModel(TypedDict):
    id: str
    display_name: str


class GeminiModelCatalog(TypedDict):
    default_model: str
    models: list[GeminiModel]


def load_gemini_model_catalog() -> GeminiModelCatalog:
    with GEMINI_MODELS_FILE.open(encoding="utf-8") as models_file:
        catalog = json.load(models_file)

    if not isinstance(catalog, dict):
        raise ValueError("Gemini model catalog must be a JSON object.")
    models = catalog.get("models")
    default_model = catalog.get("default_model")
    if not isinstance(models, list) or not models:
        raise ValueError("Gemini model catalog must contain at least one model.")
    if not isinstance(default_model, str) or not default_model:
        raise ValueError("Gemini model catalog must define a default_model.")

    normalized_models: list[GeminiModel] = []
    model_ids: set[str] = set()
    for model in models:
        if (
            not isinstance(model, dict)
            or not isinstance(model.get("id"), str)
            or not model["id"]
            or not isinstance(model.get("display_name"), str)
            or not model["display_name"]
        ):
            raise ValueError(
                "Each Gemini model must define a non-empty id and display_name."
            )
        if model["id"] in model_ids:
            raise ValueError(f"Duplicate Gemini model id: {model['id']}")
        model_ids.add(model["id"])
        normalized_models.append(
            {"id": model["id"], "display_name": model["display_name"]}
        )

    if default_model not in model_ids:
        raise ValueError("The default Gemini model must be included in models.")

    return {"default_model": default_model, "models": normalized_models}
