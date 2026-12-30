from pathlib import Path
from typing import List, Type, TypeVar, Union

from google import genai
from pydantic import BaseModel

from core.config import GEMINI_API_KEY

HTTP_OPTIONS = {"timeout": 300_000}  # milliseconds; the SDK has no limit by default

Reply = TypeVar("Reply", bound=BaseModel)


def load_system_prompt(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(path)
    return path.read_text(encoding="utf-8")


def _is_unavailable(error: Exception) -> bool:
    """True for an exhausted quota, an overloaded service or a retired model."""
    status = getattr(error, "status_code", None) or 0
    return status in (404, 429) or status >= 500


def ask_gemini(
    models: List[str],
    prompt_path: Path,
    content: Union[str, List[dict]],
    reply_type: Type[Reply],
) -> Reply:
    """Asks the first available model and returns its reply as a reply_type."""
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")

    client = genai.Client(api_key=GEMINI_API_KEY, http_options=HTTP_OPTIONS)
    system_prompt = load_system_prompt(prompt_path)
    for i, model in enumerate(models):
        try:
            interaction = client.interactions.create(
                model=model,
                system_instruction=system_prompt,
                input=content,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": reply_type.model_json_schema(),
                },
                store=False,
            )
        except Exception as error:
            if i == len(models) - 1 or not _is_unavailable(error):
                raise
            print(f"{model} is unavailable, trying {models[i + 1]}: {error}")
        else:
            return reply_type.model_validate_json(interaction.output_text)
    raise RuntimeError("No Gemini model is configured")
