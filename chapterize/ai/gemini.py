import logging
from pathlib import Path
from typing import List, Optional, Type, TypeVar, Union

from google import genai
from pydantic import BaseModel

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
TIMEOUT_MS = 300_000  # The SDK has no limit by default

Reply = TypeVar("Reply", bound=BaseModel)


def _is_unavailable(error: Exception) -> bool:
    """True for an exhausted quota, an overloaded service or a retired model."""
    status = getattr(error, "status_code", None) or 0
    return status in (404, 429) or status >= 500


class GeminiClient:
    def __init__(self, api_key: str, http_options: Optional[dict] = None):
        options = {"timeout": TIMEOUT_MS, **(http_options or {})}
        self._client = genai.Client(api_key=api_key, http_options=options)

    def ask(
        self,
        models: List[str],
        prompt: str,
        content: Union[str, List[dict]],
        reply_type: Type[Reply],
    ) -> Reply:
        """
        Asks the first available model and returns its reply as a reply_type.

        prompt: name of a file in prompts/, sent as the system instruction.
        """
        instruction = (PROMPTS / f"{prompt}.md").read_text(encoding="utf-8")
        for i, model in enumerate(models):
            try:
                interaction = self._client.interactions.create(
                    model=model,
                    system_instruction=instruction,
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
                log.warning("%s is unavailable, trying %s: %s", model, models[i + 1], error)
            else:
                return reply_type.model_validate_json(interaction.output_text)
        raise RuntimeError("No Gemini model is configured")
